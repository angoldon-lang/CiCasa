"""Motore dello scadenziario centralizzato.

Ogni modulo (utenze, condominio, inventario, manutenzioni, fiscale, documenti)
dichiara le proprie scadenze tramite `sync_*`: il motore crea, aggiorna o
rimuove la `Deadline` corrispondente in modo idempotente, cosi' che il
pannello scadenze resti allineato senza duplicati.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.deadline import DEFAULT_REMINDER_OFFSETS, Deadline
from app.models.document import Document
from app.models.enums import (
    DeadlineSeverity,
    DeadlineSource,
    DeadlineStatus,
    MaintenanceStatus,
    PaymentStatus,
    RecurrenceRule,
    TaxCollectionStatus,
)
from app.models.property import CondoItem, DeviceAsset, MaintenanceRecord, UtilityBill
from app.models.tax import TaxYear

_RECURRENCE_DAYS: dict[str, int] = {
    RecurrenceRule.MONTHLY: 30,
    RecurrenceRule.QUARTERLY: 91,
    RecurrenceRule.BIANNUAL: 182,
    RecurrenceRule.ANNUAL: 365,
}


# --------------------------------------------------------------------- primitive
def _find(db: Session, source_type: str, source_id: int, source_key: str) -> Deadline | None:
    return db.scalar(
        select(Deadline).where(
            Deadline.source_type == source_type,
            Deadline.source_id == source_id,
            Deadline.source_key == source_key,
        )
    )


def upsert_auto_deadline(
    db: Session,
    *,
    source_type: str,
    source_id: int,
    source_key: str = "main",
    title: str,
    due_date: date | None,
    description: str | None = None,
    severity: str = DeadlineSeverity.INFO,
    property_id: int | None = None,
    member_id: int | None = None,
    document_id: int | None = None,
    amount: Decimal | None = None,
    reminder_offsets: list[int] | None = None,
    obsolete: bool = False,
) -> Deadline | None:
    """Crea/aggiorna/elimina la scadenza automatica di un'entita' di origine.

    `obsolete=True` (o `due_date=None`) rimuove la scadenza: e' il caso di una
    bolletta pagata o di una garanzia cancellata.  Le scadenze gia' chiuse
    manualmente dall'utente non vengono riaperte.
    """
    existing = _find(db, source_type, source_id, source_key)

    if obsolete or due_date is None:
        if existing is not None and existing.auto_generated:
            db.delete(existing)
            db.flush()
        return None

    is_new = existing is None
    if is_new:
        existing = Deadline(
            source_type=source_type,
            source_id=source_id,
            source_key=source_key,
            auto_generated=True,
            # `status` va valorizzato esplicitamente: il default della colonna
            # viene applicato solo al flush, e qui serve gia' in Python.
            status=DeadlineStatus.OPEN,
            reminder_offsets=list(reminder_offsets or DEFAULT_REMINDER_OFFSETS),
        )
        db.add(existing)

    existing.title = title
    existing.description = description
    existing.severity = severity
    existing.property_id = property_id
    existing.member_id = member_id
    existing.document_id = document_id
    existing.amount = amount

    # La data cambia solo se la scadenza e' ancora aperta: se l'utente l'ha
    # completata o annullata, la sua decisione prevale.
    if is_new or existing.status == DeadlineStatus.OPEN:
        existing.due_date = due_date
    db.flush()
    return existing


def remove_for_source(db: Session, source_type: str, source_id: int) -> int:
    """Rimuove tutte le scadenze automatiche generate da un'entita'."""
    rows = list(
        db.scalars(
            select(Deadline).where(
                Deadline.source_type == source_type,
                Deadline.source_id == source_id,
                Deadline.auto_generated.is_(True),
            )
        ).all()
    )
    for row in rows:
        db.delete(row)
    db.flush()
    return len(rows)


# ------------------------------------------------------------- sincronizzazioni
def sync_utility_bill(db: Session, bill: UtilityBill) -> Deadline | None:
    """Scadenza di pagamento di una bolletta (sparisce quando risulta pagata)."""
    paid = bill.payment_status == PaymentStatus.PAID
    label = bill.supplier or str(bill.utility_type)
    return upsert_auto_deadline(
        db,
        source_type=DeadlineSource.UTILITY,
        source_id=bill.id,
        title=f"Pagamento bolletta {label}",
        description=(
            f"Importo {bill.amount} EUR"
            + (f" — periodo {bill.period_start} / {bill.period_end}" if bill.period_start else "")
        ),
        due_date=bill.due_date,
        severity=DeadlineSeverity.WARNING,
        property_id=bill.property_id,
        document_id=bill.document_id,
        amount=bill.amount,
        obsolete=paid,
    )


def sync_condo_item(db: Session, item: CondoItem) -> list[Deadline]:
    """Rate condominiali (pagamento) e assemblee (evento in calendario)."""
    results: list[Deadline] = []
    paid = item.payment_status == PaymentStatus.PAID

    installment = upsert_auto_deadline(
        db,
        source_type=DeadlineSource.CONDO,
        source_id=item.id,
        source_key="payment",
        title=f"Rata condominiale — {item.title}",
        description=item.description,
        due_date=item.due_date,
        severity=DeadlineSeverity.WARNING,
        property_id=item.property_id,
        document_id=item.document_id,
        amount=item.amount,
        obsolete=paid or item.due_date is None,
    )
    if installment:
        results.append(installment)

    assembly = upsert_auto_deadline(
        db,
        source_type=DeadlineSource.CONDO,
        source_id=item.id,
        source_key="assembly",
        title=f"Assemblea condominiale — {item.title}",
        description=item.description,
        due_date=item.event_date,
        severity=DeadlineSeverity.INFO,
        property_id=item.property_id,
        document_id=item.document_id,
        obsolete=item.event_date is None,
    )
    if assembly:
        results.append(assembly)
    return results


def sync_device(db: Session, device: DeviceAsset) -> list[Deadline]:
    """Garanzia ordinaria ed estensione di garanzia di un dispositivo."""
    results: list[Deadline] = []
    disposed = device.is_disposed

    warranty = upsert_auto_deadline(
        db,
        source_type=DeadlineSource.DEVICE,
        source_id=device.id,
        source_key="warranty",
        title=f"Scadenza garanzia — {device.name}",
        description=" ".join(filter(None, [device.brand, device.model])) or None,
        due_date=device.warranty_expires_at,
        severity=DeadlineSeverity.INFO,
        property_id=device.property_id,
        # Reminder anticipati: serve tempo per far valere la garanzia.
        reminder_offsets=[60, 30, 7],
        obsolete=disposed or device.warranty_expires_at is None,
    )
    if warranty:
        results.append(warranty)

    extended = upsert_auto_deadline(
        db,
        source_type=DeadlineSource.DEVICE,
        source_id=device.id,
        source_key="warranty_extended",
        title=f"Scadenza estensione garanzia — {device.name}",
        due_date=device.extended_warranty_expires_at,
        severity=DeadlineSeverity.INFO,
        property_id=device.property_id,
        reminder_offsets=[60, 30, 7],
        obsolete=disposed or device.extended_warranty_expires_at is None,
    )
    if extended:
        results.append(extended)
    return results


def sync_maintenance(db: Session, record: MaintenanceRecord, property_id: int) -> Deadline | None:
    """Manutenzione programmata (es. revisione caldaia)."""
    done = record.status != MaintenanceStatus.PLANNED or record.performed_at is not None
    return upsert_auto_deadline(
        db,
        source_type=DeadlineSource.MAINTENANCE,
        source_id=record.id,
        title=f"Manutenzione — {record.title}",
        description=record.notes,
        due_date=record.scheduled_for,
        severity=DeadlineSeverity.WARNING,
        property_id=property_id,
        amount=record.cost,
        obsolete=done or record.scheduled_for is None,
    )


def sync_document_expiry(
    db: Session, document: Document, expires_at: date | None
) -> Deadline | None:
    """Scadenza di un documento personale (carta d'identita', passaporto, patente)."""
    return upsert_auto_deadline(
        db,
        source_type=DeadlineSource.DOCUMENT,
        source_id=document.id,
        title=f"Scadenza documento — {document.title}",
        due_date=expires_at,
        severity=DeadlineSeverity.WARNING,
        property_id=document.property_id,
        member_id=document.owner_member_id,
        document_id=document.id,
        reminder_offsets=[90, 60, 30, 7],
        obsolete=expires_at is None,
    )


def sync_tax_year(
    db: Session, tax_year: TaxYear, deadline_day: date | None = None
) -> Deadline | None:
    """Promemoria di consegna al commercialista per l'anno d'imposta.

    Riferimento predefinito: 30 settembre dell'anno successivo, termine
    ordinario di presentazione del modello 730 telematico.  E' un promemoria
    interno alla famiglia, non un termine legale certificato: resta
    modificabile a mano sulla scadenza generata.
    """
    closed = tax_year.status in (TaxCollectionStatus.SUBMITTED, TaxCollectionStatus.ARCHIVED)
    due = deadline_day or date(tax_year.year + 1, 9, 30)
    return upsert_auto_deadline(
        db,
        source_type=DeadlineSource.TAX,
        source_id=tax_year.id,
        title=f"Consegna documenti al commercialista — anno {tax_year.year}",
        description=(
            f"Raccolta fiscale di {tax_year.member.display_name}" if tax_year.member else None
        ),
        due_date=due,
        severity=DeadlineSeverity.WARNING,
        member_id=tax_year.member_id,
        reminder_offsets=[90, 60, 30, 15, 7],
        obsolete=closed,
    )


# ------------------------------------------------------------------- ricorrenze
def next_occurrence(deadline: Deadline) -> date | None:
    """Data della prossima occorrenza per una scadenza ricorrente."""
    if deadline.recurrence == RecurrenceRule.NONE:
        return None
    if deadline.recurrence == RecurrenceRule.CUSTOM:
        interval = deadline.recurrence_interval_days
        if not interval or interval <= 0:
            return None
        candidate = deadline.due_date + timedelta(days=interval)
    elif deadline.recurrence == RecurrenceRule.ANNUAL:
        # Mantiene giorno e mese, gestendo il 29 febbraio.
        try:
            candidate = deadline.due_date.replace(year=deadline.due_date.year + 1)
        except ValueError:
            candidate = deadline.due_date.replace(year=deadline.due_date.year + 1, day=28)
    else:
        candidate = deadline.due_date + timedelta(days=_RECURRENCE_DAYS[deadline.recurrence])

    if deadline.recurrence_until and candidate > deadline.recurrence_until:
        return None
    return candidate


def complete(db: Session, deadline: Deadline) -> Deadline | None:
    """Chiude una scadenza e genera l'occorrenza successiva se ricorrente."""
    deadline.status = DeadlineStatus.COMPLETED
    deadline.completed_at = datetime.now(UTC)

    following = next_occurrence(deadline)
    if following is None:
        db.flush()
        return None

    successor = Deadline(
        title=deadline.title,
        description=deadline.description,
        due_date=following,
        severity=deadline.severity,
        # L'occorrenza successiva e' una scadenza autonoma: non eredita
        # l'origine automatica, altrimenti violerebbe il vincolo di unicita'.
        source_type=DeadlineSource.MANUAL,
        auto_generated=False,
        property_id=deadline.property_id,
        member_id=deadline.member_id,
        assignee_id=deadline.assignee_id,
        amount=deadline.amount,
        recurrence=deadline.recurrence,
        recurrence_interval_days=deadline.recurrence_interval_days,
        recurrence_until=deadline.recurrence_until,
        reminder_offsets=list(deadline.reminder_offsets or DEFAULT_REMINDER_OFFSETS),
    )
    db.add(successor)
    db.flush()
    return successor


def upcoming(
    db: Session, within_days: int = 30, property_ids: list[int] | None = None
) -> list[Deadline]:
    """Scadenze aperte entro N giorni, incluse quelle gia' scadute."""
    horizon = date.today() + timedelta(days=within_days)
    stmt = (
        select(Deadline)
        .where(Deadline.status == DeadlineStatus.OPEN, Deadline.due_date <= horizon)
        .order_by(Deadline.due_date.asc())
    )
    if property_ids is not None:
        stmt = stmt.where(Deadline.property_id.in_(property_ids))
    return list(db.scalars(stmt).all())
