"""Scadenziario centralizzato: elenco, calendario, azioni rapide."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    CurrentUser,
    DbSession,
    DeleterUser,
    EditorUser,
    bad_request,
    not_found,
)
from app.models.deadline import Deadline
from app.models.enums import (
    AuditAction,
    DeadlineSeverity,
    DeadlineSource,
    DeadlineStatus,
    Permission,
)
from app.schemas.common import Message, Page
from app.schemas.deadline import (
    CalendarBucket,
    DeadlineCalendar,
    DeadlineCreate,
    DeadlinePostpone,
    DeadlineRead,
    DeadlineUpdate,
)
from app.services import audit
from app.services import deadlines as deadline_service
from app.services.permissions import accessible_scope_ids

router = APIRouter(prefix="/deadlines", tags=["Scadenze"])

# Fasce della timeline richieste dalla Home dashboard.
BUCKETS: list[tuple[str, int, int | None]] = [
    ("Entro 30 giorni", 0, 30),
    ("Entro 60 giorni", 31, 60),
    ("Entro 90 giorni", 61, 90),
    ("Oltre 90 giorni", 91, None),
]


def _to_read(deadline: Deadline, today: date | None = None) -> DeadlineRead:
    today = today or date.today()
    data = DeadlineRead.model_validate(deadline)
    data.days_left = deadline.days_until_due(today)
    data.effective_severity = deadline.computed_severity(today)
    if deadline.property is not None:
        data.property_name = deadline.property.name
    if deadline.member is not None:
        data.member_name = deadline.member.display_name
    return data


def _scoped(db: DbSession, user, stmt):
    """Restringe la query alle case visibili all'utente."""
    allowed = accessible_scope_ids(db, user, "property", Permission.READ)
    if allowed is not None:
        stmt = stmt.where((Deadline.property_id.is_(None)) | (Deadline.property_id.in_(allowed)))
    return stmt


def _load_options(stmt):
    return stmt.options(selectinload(Deadline.member), selectinload(Deadline.property))


@router.get("", response_model=Page[DeadlineRead], summary="Elenco scadenze")
def list_deadlines(
    db: DbSession,
    user: CurrentUser,
    status_filter: DeadlineStatus | None = Query(default=None, alias="status"),
    severity: DeadlineSeverity | None = None,
    source_type: DeadlineSource | None = None,
    property_id: int | None = None,
    member_id: int | None = None,
    assignee_id: int | None = None,
    within_days: int | None = Query(default=None, ge=0, le=3650),
    overdue_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    stmt = _scoped(db, user, select(Deadline))
    if status_filter is not None:
        stmt = stmt.where(Deadline.status == status_filter)
    if severity is not None:
        stmt = stmt.where(Deadline.severity == severity)
    if source_type is not None:
        stmt = stmt.where(Deadline.source_type == source_type)
    if property_id is not None:
        stmt = stmt.where(Deadline.property_id == property_id)
    if member_id is not None:
        stmt = stmt.where(Deadline.member_id == member_id)
    if assignee_id is not None:
        stmt = stmt.where(Deadline.assignee_id == assignee_id)
    if within_days is not None:
        stmt = stmt.where(Deadline.due_date <= date.today() + timedelta(days=within_days))
    if overdue_only:
        stmt = stmt.where(Deadline.due_date < date.today(), Deadline.status == DeadlineStatus.OPEN)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        _load_options(stmt)
        .order_by(Deadline.due_date.asc(), Deadline.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page.build([_to_read(r) for r in rows], total, page, page_size)


@router.get("/calendar", response_model=DeadlineCalendar, summary="Timeline 30/60/90 giorni")
def calendar(db: DbSession, user: CurrentUser, property_id: int | None = None):
    today = date.today()
    stmt = _scoped(db, user, select(Deadline).where(Deadline.status == DeadlineStatus.OPEN))
    if property_id is not None:
        stmt = stmt.where(Deadline.property_id == property_id)

    rows = list(db.scalars(_load_options(stmt).order_by(Deadline.due_date.asc())).all())

    overdue = [_to_read(r, today) for r in rows if r.due_date < today]
    buckets: list[CalendarBucket] = []
    for label, from_days, to_days in BUCKETS:
        selected = [
            r
            for r in rows
            if r.due_date >= today
            and from_days <= (r.due_date - today).days
            and (to_days is None or (r.due_date - today).days <= to_days)
        ]
        buckets.append(
            CalendarBucket(
                label=label,
                from_days=from_days,
                to_days=to_days,
                count=len(selected),
                total_amount=sum(
                    (Decimal(str(r.amount)) for r in selected if r.amount is not None),
                    Decimal("0"),
                ),
                items=[_to_read(r, today) for r in selected],
            )
        )

    return DeadlineCalendar(
        reference_date=today, overdue=overdue, buckets=buckets, total_open=len(rows)
    )


@router.post(
    "",
    response_model=DeadlineRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una scadenza manuale",
)
def create_deadline(payload: DeadlineCreate, request: Request, db: DbSession, user: EditorUser):
    if payload.recurrence == "custom" and not payload.recurrence_interval_days:
        raise bad_request("Per una ricorrenza personalizzata indicare l'intervallo in giorni.")

    deadline = Deadline(
        **payload.model_dump(),
        source_type=DeadlineSource.MANUAL,
        status=DeadlineStatus.OPEN,
        auto_generated=False,
    )
    db.add(deadline)
    db.flush()
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="deadline",
        entity_id=deadline.id,
        summary=f"Scadenza creata: {deadline.title}",
        request=request,
    )
    db.commit()
    return _to_read(deadline)


@router.get("/{deadline_id}", response_model=DeadlineRead, summary="Dettaglio scadenza")
def read_deadline(deadline_id: int, db: DbSession, user: CurrentUser):
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise not_found("Scadenza")
    return _to_read(deadline)


@router.patch("/{deadline_id}", response_model=DeadlineRead, summary="Aggiorna una scadenza")
def update_deadline(
    deadline_id: int,
    payload: DeadlineUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise not_found("Scadenza")

    changes = payload.model_dump(exclude_unset=True)
    # Le scadenze automatiche restano agganciate alla loro origine: si puo'
    # cambiare priorita', assegnatario e reminder, non la data (che verrebbe
    # comunque riscritta alla prossima sincronizzazione del modulo di origine).
    if deadline.auto_generated and "due_date" in changes:
        raise bad_request(
            "Questa scadenza e' generata automaticamente: per cambiarne la data "
            "modificare l'elemento di origine (bolletta, rata, garanzia...)."
        )

    for field, value in changes.items():
        setattr(deadline, field, value)
    if changes.get("status") == DeadlineStatus.COMPLETED and deadline.completed_at is None:
        deadline.completed_at = datetime.now(UTC)

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="deadline",
        entity_id=deadline.id,
        summary=f"Scadenza aggiornata: {deadline.title}",
        request=request,
    )
    db.commit()
    return _to_read(deadline)


@router.post(
    "/{deadline_id}/complete", response_model=DeadlineRead, summary="Segna come completata"
)
def complete_deadline(deadline_id: int, request: Request, db: DbSession, user: EditorUser):
    """Chiude la scadenza; se ricorrente, crea subito l'occorrenza successiva."""
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise not_found("Scadenza")
    if deadline.status == DeadlineStatus.COMPLETED:
        raise bad_request("La scadenza risulta gia' completata.")

    successor = deadline_service.complete(db, deadline)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="deadline",
        entity_id=deadline.id,
        summary=f"Scadenza completata: {deadline.title}"
        + (f" (prossima: {successor.due_date})" if successor else ""),
        request=request,
    )
    db.commit()
    return _to_read(deadline)


@router.post("/{deadline_id}/postpone", response_model=DeadlineRead, summary="Rinvia una scadenza")
def postpone_deadline(
    deadline_id: int,
    payload: DeadlinePostpone,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise not_found("Scadenza")
    if payload.new_date <= deadline.due_date:
        raise bad_request("La nuova data deve essere successiva a quella attuale.")

    deadline.postponed_to = payload.new_date
    deadline.due_date = payload.new_date
    deadline.status = DeadlineStatus.OPEN
    if payload.reason:
        deadline.description = (
            f"{deadline.description}\n[Rinvio] {payload.reason}"
            if deadline.description
            else f"[Rinvio] {payload.reason}"
        )

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="deadline",
        entity_id=deadline.id,
        summary=f"Scadenza rinviata al {payload.new_date}",
        request=request,
    )
    db.commit()
    return _to_read(deadline)


@router.delete("/{deadline_id}", response_model=Message, summary="Elimina o annulla una scadenza")
def delete_deadline(deadline_id: int, request: Request, db: DbSession, user: DeleterUser):
    deadline = db.get(Deadline, deadline_id)
    if deadline is None:
        raise not_found("Scadenza")

    title = deadline.title
    if deadline.auto_generated:
        # Non si cancella: tornerebbe alla prossima sincronizzazione.
        # La si annulla, cosi' sparisce dalla timeline senza riapparire.
        deadline.status = DeadlineStatus.CANCELLED
        audit.record(
            db,
            AuditAction.UPDATE,
            user=user,
            entity_type="deadline",
            entity_id=deadline.id,
            summary=f"Scadenza automatica annullata: {title}",
            request=request,
        )
        db.commit()
        return Message(
            detail="Scadenza annullata. Essendo automatica, resta collegata "
            "all'elemento di origine."
        )

    db.delete(deadline)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="deadline",
        entity_id=deadline_id,
        summary=f"Scadenza eliminata: {title}",
        request=request,
    )
    db.commit()
    return Message(detail="Scadenza eliminata.")
