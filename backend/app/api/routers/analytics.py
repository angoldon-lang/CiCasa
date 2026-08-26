"""Dashboard e reporting: home, utenze, documenti, fiscale, scadenze."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession
from app.models.deadline import Deadline
from app.models.document import Document, FileBlob
from app.models.enums import (
    DeadlineSource,
    DeadlineStatus,
    PaymentStatus,
    Permission,
    TaxVerificationStatus,
)
from app.models.property import Property, UtilityBill
from app.models.tax import TaxDocument, TaxYear
from app.schemas.analytics import (
    DeadlineAnalytics,
    DocumentAnalytics,
    HomeOverview,
    MonthlyPoint,
    QuickStat,
    SeriesByKey,
    TaxAnalytics,
    UtilityAnalytics,
)
from app.services import notifications
from app.services.permissions import accessible_scope_ids

router = APIRouter(prefix="/analytics", tags=["Dashboard"])

# Soglia oltre la quale una bolletta e' segnalata come anomala rispetto
# alla media storica della stessa casa e dello stesso tipo di utenza.
ANOMALY_THRESHOLD = Decimal("1.40")
ANOMALY_MIN_SAMPLES = 3


# ------------------------------------------------------------------ utility
def _month_key(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def _month_range(months: int, reference: date | None = None) -> list[str]:
    reference = reference or date.today()
    keys: list[str] = []
    year, month = reference.year, reference.month
    for _ in range(months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(keys))


def _allowed_properties(db: DbSession, user) -> list[int] | None:
    return accessible_scope_ids(db, user, "property", Permission.READ)


def _bill_query(db: DbSession, user):
    stmt = select(UtilityBill)
    allowed = _allowed_properties(db, user)
    if allowed is not None:
        stmt = stmt.where(UtilityBill.property_id.in_(allowed))
    return stmt


def _percent_delta(current: Decimal, previous: Decimal) -> float | None:
    if previous == 0:
        return None
    return float(round((current - previous) / previous * 100, 1))


# --------------------------------------------------------------------- home
@router.get("/overview", response_model=HomeOverview, summary="Cruscotto della Home")
def overview(db: DbSession, user: CurrentUser):
    """Tutti i dati della schermata iniziale in una sola chiamata.

    La Home deve caricare in meno di 2 secondi anche su NAS: un solo round-trip
    evita la cascata di richieste che rallenterebbe la PWA su rete domestica.
    """
    today = date.today()
    allowed = _allowed_properties(db, user)

    # --- scadenze -----------------------------------------------------------
    deadline_stmt = (
        select(Deadline)
        .options(selectinload(Deadline.member), selectinload(Deadline.property))
        .where(Deadline.status == DeadlineStatus.OPEN)
        .order_by(Deadline.due_date.asc())
    )
    if allowed is not None:
        deadline_stmt = deadline_stmt.where(
            (Deadline.property_id.is_(None)) | (Deadline.property_id.in_(allowed))
        )
    open_deadlines = list(db.scalars(deadline_stmt).all())

    from app.api.routers.deadlines import _to_read as deadline_to_read

    overdue = [deadline_to_read(d, today) for d in open_deadlines if d.due_date < today]

    def _window(low: int, high: int):
        return [
            deadline_to_read(d, today)
            for d in open_deadlines
            if d.due_date >= today and low <= (d.due_date - today).days <= high
        ]

    within_30, within_60, within_90 = _window(0, 30), _window(31, 60), _window(61, 90)
    warranties = [
        deadline_to_read(d, today)
        for d in open_deadlines
        if d.source_type == DeadlineSource.DEVICE
        and d.due_date >= today
        and (d.due_date - today).days <= 90
    ]

    # --- utenze -------------------------------------------------------------
    current_key = _month_key(today)
    previous_month = today.replace(day=1) - timedelta(days=1)
    previous_key = _month_key(previous_month)

    monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    unpaid_count, unpaid_amount = 0, Decimal("0")
    for bill in db.scalars(_bill_query(db, user)).all():
        reference = bill.period_start or bill.issue_date or bill.due_date
        if reference:
            monthly[_month_key(reference)] += Decimal(str(bill.amount))
        if bill.payment_status in (PaymentStatus.UNPAID, PaymentStatus.OVERDUE):
            unpaid_count += 1
            unpaid_amount += Decimal(str(bill.amount))

    current_cost = monthly.get(current_key, Decimal("0"))
    previous_cost = monthly.get(previous_key, Decimal("0"))

    # --- documenti recenti --------------------------------------------------
    from app.api.routers.documents import _to_read as document_to_read

    document_stmt = (
        select(Document)
        .options(
            selectinload(Document.blob),
            selectinload(Document.category),
            selectinload(Document.property),
            selectinload(Document.owner_member),
            selectinload(Document.tags),
        )
        .where(
            Document.is_archived.is_(False),
            Document.data_class.in_([str(dc) for dc in user.allowed_data_classes()]),
        )
        .order_by(Document.created_at.desc())
        .limit(8)
    )
    if allowed is not None:
        document_stmt = document_stmt.where(
            (Document.property_id.is_(None)) | (Document.property_id.in_(allowed))
        )
    recent_documents = [document_to_read(d) for d in db.scalars(document_stmt).all()]

    # --- raccolte fiscali incomplete ---------------------------------------
    incomplete: list[dict] = []
    for tax_year in db.scalars(
        select(TaxYear)
        .options(selectinload(TaxYear.member), selectinload(TaxYear.documents))
        .where(TaxYear.status.in_(["open", "in_review"]))
        .order_by(TaxYear.year.desc())
    ).all():
        to_verify = sum(
            1 for d in tax_year.documents if d.verification_status == TaxVerificationStatus.TO_CHECK
        )
        if not tax_year.documents or to_verify:
            incomplete.append(
                {
                    "tax_year_id": tax_year.id,
                    "member_id": tax_year.member_id,
                    "member_name": tax_year.member.display_name if tax_year.member else "",
                    "year": tax_year.year,
                    "status": tax_year.status,
                    "document_count": len(tax_year.documents),
                    "to_verify": to_verify,
                }
            )

    # --- indicatori rapidi --------------------------------------------------
    delta = _percent_delta(current_cost, previous_cost)
    stats = [
        QuickStat(
            label="Scadenze entro 30 giorni",
            value=str(len(within_30) + len(overdue)),
            hint=f"{len(overdue)} gia' scadute" if overdue else "Nessun arretrato",
            trend="up" if overdue else "flat",
        ),
        QuickStat(
            label="Utenze mese corrente",
            value=f"{current_cost:.2f} EUR",
            delta_percent=delta,
            trend=("up" if delta and delta > 0 else "down" if delta and delta < 0 else "flat"),
            hint=f"Mese precedente {previous_cost:.2f} EUR",
        ),
        QuickStat(
            label="Bollette da pagare",
            value=str(unpaid_count),
            hint=f"{unpaid_amount:.2f} EUR complessivi",
            trend="up" if unpaid_count else "flat",
        ),
        QuickStat(
            label="Garanzie in scadenza",
            value=str(len(warranties)),
            hint="Entro 90 giorni",
            trend="up" if warranties else "flat",
        ),
    ]

    return HomeOverview(
        generated_at=today,
        stats=stats,
        deadlines_30=within_30,
        deadlines_60=within_60,
        deadlines_90=within_90,
        overdue=overdue,
        recent_documents=recent_documents,
        expiring_warranties=warranties,
        utilities_current_month=current_cost,
        utilities_previous_month=previous_cost,
        utilities_delta_percent=delta,
        unpaid_bills_count=unpaid_count,
        unpaid_bills_amount=unpaid_amount,
        incomplete_tax_years=incomplete,
        unread_notifications=notifications.unread_count(db, user),
    )


# ------------------------------------------------------------------- utenze
@router.get("/utilities", response_model=UtilityAnalytics, summary="Dashboard utenze")
def utilities_analytics(
    db: DbSession,
    user: CurrentUser,
    months: int = Query(default=12, ge=1, le=60),
    property_id: int | None = None,
    utility_type: str | None = None,
    supplier: str | None = None,
    payment_status: PaymentStatus | None = None,
):
    today = date.today()
    period_from = (today.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)

    stmt = _bill_query(db, user)
    if property_id is not None:
        stmt = stmt.where(UtilityBill.property_id == property_id)
    if utility_type:
        stmt = stmt.where(UtilityBill.utility_type == utility_type)
    if supplier:
        stmt = stmt.where(UtilityBill.supplier.ilike(f"%{supplier}%"))
    if payment_status is not None:
        stmt = stmt.where(UtilityBill.payment_status == payment_status)

    bills = list(db.scalars(stmt).all())
    property_names = {p.id: p.name for p in db.scalars(select(Property)).all()}

    keys = _month_range(months, today)
    by_month: dict[str, dict] = {
        k: {"amount": Decimal("0"), "consumption": Decimal("0"), "count": 0} for k in keys
    }
    by_type: dict[str, dict] = defaultdict(
        lambda: {"total": Decimal("0"), "points": defaultdict(lambda: Decimal("0"))}
    )
    by_property: dict[int, dict] = defaultdict(
        lambda: {"total": Decimal("0"), "points": defaultdict(lambda: Decimal("0"))}
    )
    by_supplier: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    # Storico per il calcolo delle anomalie: media per (casa, tipo utenza).
    history: dict[tuple[int, str], list[Decimal]] = defaultdict(list)

    total = Decimal("0")
    for bill in bills:
        reference = bill.period_start or bill.issue_date or bill.due_date
        if reference is None:
            continue
        key = _month_key(reference)
        amount = Decimal(str(bill.amount))
        history[(bill.property_id, bill.utility_type)].append(amount)

        if key in by_month:
            by_month[key]["amount"] += amount
            by_month[key]["count"] += 1
            if bill.consumption is not None:
                by_month[key]["consumption"] += Decimal(str(bill.consumption))
            total += amount

        by_type[bill.utility_type]["total"] += amount
        by_type[bill.utility_type]["points"][key] += amount
        by_property[bill.property_id]["total"] += amount
        by_property[bill.property_id]["points"][key] += amount
        if bill.supplier:
            by_supplier[bill.supplier] += amount

    # --- anomalie -----------------------------------------------------------
    anomalies: list[dict] = []
    for bill in bills:
        samples = history[(bill.property_id, bill.utility_type)]
        if len(samples) < ANOMALY_MIN_SAMPLES:
            continue
        others = [s for s in samples if s != Decimal(str(bill.amount))] or samples
        average = sum(others) / len(others)
        amount = Decimal(str(bill.amount))
        if average > 0 and amount > average * ANOMALY_THRESHOLD:
            anomalies.append(
                {
                    "bill_id": bill.id,
                    "property_id": bill.property_id,
                    "property_name": property_names.get(bill.property_id, ""),
                    "utility_type": bill.utility_type,
                    "period": _month_key(bill.period_start) if bill.period_start else None,
                    "amount": str(amount),
                    "average": str(round(average, 2)),
                    "increase_percent": float(round((amount - average) / average * 100, 1)),
                }
            )
    anomalies.sort(key=lambda a: a["increase_percent"], reverse=True)

    # --- periodi senza bolletta --------------------------------------------
    missing: list[dict] = []
    seen: dict[tuple[int, str], set[str]] = defaultdict(set)
    for bill in bills:
        if bill.period_start:
            seen[(bill.property_id, bill.utility_type)].add(_month_key(bill.period_start))
    for (prop_id, u_type), periods in seen.items():
        # Segnalato solo se la fornitura ha una storia sufficiente a dedurre
        # una cadenza: sotto le 3 bollette il dato non e' significativo.
        if len(periods) < ANOMALY_MIN_SAMPLES:
            continue
        recent_keys = [k for k in keys if k >= min(periods)]
        gaps = [k for k in recent_keys if k not in periods]
        # Una cadenza bimestrale genera "buchi" fisiologici: si segnala solo
        # se manca piu' della meta' dei periodi attesi.
        if gaps and len(gaps) <= len(recent_keys) // 2:
            missing.append(
                {
                    "property_id": prop_id,
                    "property_name": property_names.get(prop_id, ""),
                    "utility_type": u_type,
                    "missing_periods": gaps[-6:],
                }
            )

    months_with_data = sum(1 for v in by_month.values() if v["count"]) or 1

    return UtilityAnalytics(
        period_from=period_from,
        period_to=today,
        total_amount=total,
        average_monthly=(total / months_with_data).quantize(Decimal("0.01")),
        by_month=[
            MonthlyPoint(
                period=k,
                amount=v["amount"],
                consumption=v["consumption"] or None,
                count=v["count"],
            )
            for k, v in by_month.items()
        ],
        by_utility_type=[
            SeriesByKey(
                key=k,
                label=k,
                total=v["total"],
                points=[
                    MonthlyPoint(period=p, amount=v["points"].get(p, Decimal("0"))) for p in keys
                ],
            )
            for k, v in sorted(by_type.items(), key=lambda kv: kv[1]["total"], reverse=True)
        ],
        by_property=[
            SeriesByKey(
                key=str(k),
                label=property_names.get(k, f"Casa {k}"),
                total=v["total"],
                points=[
                    MonthlyPoint(period=p, amount=v["points"].get(p, Decimal("0"))) for p in keys
                ],
            )
            for k, v in sorted(by_property.items(), key=lambda kv: kv[1]["total"], reverse=True)
        ],
        by_supplier=[
            SeriesByKey(key=k, label=k, total=v)
            for k, v in sorted(by_supplier.items(), key=lambda kv: kv[1], reverse=True)
        ],
        anomalies=anomalies[:20],
        missing_periods=missing,
    )


# ---------------------------------------------------------------- documenti
@router.get("/documents", response_model=DocumentAnalytics, summary="Dashboard documenti")
def documents_analytics(
    db: DbSession, user: CurrentUser, months: int = Query(default=12, ge=1, le=60)
):
    allowed_classes = [str(dc) for dc in user.allowed_data_classes()]
    stmt = select(Document).where(Document.data_class.in_(allowed_classes))
    allowed = _allowed_properties(db, user)
    if allowed is not None:
        stmt = stmt.where((Document.property_id.is_(None)) | (Document.property_id.in_(allowed)))

    documents = list(db.scalars(stmt.options(selectinload(Document.category))).all())
    keys = _month_range(months)

    by_month: dict[str, int] = {k: 0 for k in keys}
    by_category: dict[str, int] = defaultdict(int)
    by_class: dict[str, int] = defaultdict(int)
    missing_metadata = duplicates = 0

    for document in documents:
        key = _month_key(document.created_at.date())
        if key in by_month:
            by_month[key] += 1
        by_category[document.category.name if document.category else "Senza categoria"] += 1
        by_class[document.data_class] += 1
        if not document.category_id or not document.document_date:
            missing_metadata += 1
        if document.is_duplicate:
            duplicates += 1

    to_verify = int(
        db.scalar(
            select(func.count(TaxDocument.id)).where(
                TaxDocument.verification_status == TaxVerificationStatus.TO_CHECK
            )
        )
        or 0
    )

    storage_by_kind: dict[str, int] = defaultdict(int)
    total_bytes = 0
    for mime, size in db.execute(
        select(FileBlob.mime_type, func.sum(FileBlob.size_bytes)).group_by(FileBlob.mime_type)
    ).all():
        kind = (
            "PDF"
            if mime == "application/pdf"
            else ("Immagini" if str(mime).startswith("image/") else "Altro")
        )
        storage_by_kind[kind] += int(size or 0)
        total_bytes += int(size or 0)

    from app.api.routers.documents import _to_read as document_to_read

    recent = db.scalars(
        stmt.options(
            selectinload(Document.blob),
            selectinload(Document.category),
            selectinload(Document.property),
            selectinload(Document.owner_member),
            selectinload(Document.tags),
        )
        .order_by(Document.created_at.desc())
        .limit(10)
    ).all()

    return DocumentAnalytics(
        total=len(documents),
        by_month=[MonthlyPoint(period=k, count=v) for k, v in by_month.items()],
        by_category=[
            SeriesByKey(key=k, label=k, total=Decimal(v))
            for k, v in sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)
        ],
        by_data_class=dict(by_class),
        missing_metadata=missing_metadata,
        to_verify=to_verify,
        duplicates=duplicates,
        storage_bytes=total_bytes,
        storage_by_kind=dict(storage_by_kind),
        recent=[document_to_read(d) for d in recent],
    )


# ------------------------------------------------------------------ fiscale
@router.get("/tax", response_model=TaxAnalytics, summary="Dashboard fiscale")
def tax_analytics(db: DbSession, user: CurrentUser, year: int | None = None):
    year = year or date.today().year

    tax_years = list(
        db.scalars(
            select(TaxYear)
            .options(
                selectinload(TaxYear.member),
                selectinload(TaxYear.documents).selectinload(TaxDocument.category),
            )
            .where(TaxYear.year == year)
        ).all()
    )

    by_member: list[dict] = []
    by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    category_counts: dict[str, int] = defaultdict(int)
    collection_status: dict[str, int] = defaultdict(int)
    total = Decimal("0")
    to_verify = 0

    for tax_year in tax_years:
        collection_status[tax_year.status] += 1
        member_total = Decimal("0")
        member_to_verify = 0
        for tax_doc in tax_year.documents:
            if tax_doc.verification_status == TaxVerificationStatus.TO_CHECK:
                member_to_verify += 1
                to_verify += 1
            if tax_doc.amount is not None and tax_doc.is_exportable:
                amount = Decimal(str(tax_doc.amount))
                member_total += amount
                by_category[tax_doc.category.name] += amount
            category_counts[tax_doc.category.name] += 1
        total += member_total
        by_member.append(
            {
                "member_id": tax_year.member_id,
                "member_name": tax_year.member.display_name if tax_year.member else "",
                "tax_year_id": tax_year.id,
                "status": tax_year.status,
                "document_count": len(tax_year.documents),
                "to_verify": member_to_verify,
                "total_amount": str(member_total),
            }
        )

    from app.models.tax import ExportJob

    last = db.scalar(
        select(ExportJob)
        .options(selectinload(ExportJob.member))
        .where(ExportJob.year == year, ExportJob.status == "completed")
        .order_by(ExportJob.completed_at.desc())
        .limit(1)
    )

    return TaxAnalytics(
        year=year,
        by_member=sorted(by_member, key=lambda m: m["member_name"]),
        by_category=[
            SeriesByKey(key=k, label=f"{k} ({category_counts[k]})", total=v)
            for k, v in sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)
        ],
        total_amount=total,
        to_verify=to_verify,
        collection_status=dict(collection_status),
        last_export=(
            {
                "uid": last.uid,
                "filename": last.filename,
                "member_name": last.member.display_name if last.member else None,
                "document_count": last.document_count,
                "completed_at": last.completed_at.isoformat() if last.completed_at else None,
            }
            if last
            else None
        ),
    )


# ----------------------------------------------------------------- scadenze
@router.get("/deadlines", response_model=DeadlineAnalytics, summary="Dashboard scadenze")
def deadlines_analytics(db: DbSession, user: CurrentUser):
    today = date.today()
    allowed = _allowed_properties(db, user)

    stmt = select(Deadline)
    if allowed is not None:
        stmt = stmt.where((Deadline.property_id.is_(None)) | (Deadline.property_id.in_(allowed)))
    all_deadlines = list(db.scalars(stmt).all())

    by_severity: dict[str, int] = defaultdict(int)
    by_source: dict[str, int] = defaultdict(int)
    by_month: dict[str, int] = {k: 0 for k in _month_range(6, today + timedelta(days=150))}
    open_total = overdue_total = 0

    for deadline in all_deadlines:
        if deadline.status == DeadlineStatus.OPEN:
            open_total += 1
            by_severity[deadline.computed_severity(today)] += 1
            by_source[deadline.source_type] += 1
            if deadline.due_date < today:
                overdue_total += 1
            key = _month_key(deadline.due_date)
            if key in by_month:
                by_month[key] += 1

    horizon = today - timedelta(days=90)
    recent = [d for d in all_deadlines if d.due_date >= horizon and d.due_date <= today]
    completed = sum(1 for d in recent if d.status == DeadlineStatus.COMPLETED)
    rate = round(completed / len(recent) * 100, 1) if recent else 100.0

    return DeadlineAnalytics(
        open_total=open_total,
        overdue_total=overdue_total,
        by_severity=dict(by_severity),
        by_source=dict(by_source),
        by_month=[MonthlyPoint(period=k, count=v) for k, v in by_month.items()],
        completion_rate_90d=rate,
    )
