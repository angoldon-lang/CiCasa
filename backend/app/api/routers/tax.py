"""Modulo fiscale: raccolta per familiare/anno ed export commercialista."""

from __future__ import annotations

import contextlib
from collections import defaultdict
from datetime import date
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    AdminUser,
    CurrentUser,
    DbSession,
    DeleterUser,
    EditorUser,
    ExporterUser,
    bad_request,
    forbidden,
    not_found,
)
from app.models.document import Document
from app.models.enums import (
    AuditAction,
    ExportStatus,
    Permission,
    TaxCollectionStatus,
    TaxVerificationStatus,
)
from app.models.tax import ExportJob, TaxCategory, TaxDocument, TaxYear
from app.models.user import FamilyMember
from app.schemas.common import Message
from app.schemas.tax import (
    ExportJobRead,
    ExportPreview,
    ExportRequest,
    TaxCategoryCreate,
    TaxCategoryRead,
    TaxCategoryUpdate,
    TaxDocumentCreate,
    TaxDocumentRead,
    TaxDocumentUpdate,
    TaxYearCreate,
    TaxYearDetail,
    TaxYearRead,
    TaxYearUpdate,
)
from app.services import audit, tax_export
from app.services import deadlines as deadline_service
from app.services.permissions import has_scope_access

router = APIRouter(tags=["Fiscale"])


# ------------------------------------------------------------------ helper
def _check_member_access(db: DbSession, user, member_id: int, permission=Permission.READ) -> None:
    """L'area fiscale di un familiare e' isolata: serve accesso esplicito."""
    if user.is_admin:
        return
    if not has_scope_access(db, user, "member", member_id, permission):
        raise forbidden("Non hai accesso all'area fiscale di questo familiare.")
    if not has_scope_access(db, user, "tax", member_id, permission):
        raise forbidden("Non hai accesso al modulo fiscale di questo familiare.")


def _tax_year_read(db: DbSession, tax_year: TaxYear) -> TaxYearRead:
    data = TaxYearRead.model_validate(tax_year)
    data.member_name = tax_year.member.display_name if tax_year.member else None
    documents = tax_year.documents
    data.document_count = len(documents)
    data.to_verify_count = sum(
        1 for d in documents if d.verification_status == TaxVerificationStatus.TO_CHECK
    )
    data.total_amount = sum(
        (Decimal(str(d.amount)) for d in documents if d.amount is not None and d.is_exportable),
        Decimal("0"),
    )
    return data


def _tax_document_read(tax_doc: TaxDocument) -> TaxDocumentRead:
    data = TaxDocumentRead.model_validate(tax_doc)
    if tax_doc.category is not None:
        data.category_code = tax_doc.category.code
        data.category_name = tax_doc.category.name
    if tax_doc.document is not None:
        data.document_title = tax_doc.document.title
    return data


def _load_year(db: DbSession, tax_year_id: int) -> TaxYear:
    tax_year = db.scalar(
        select(TaxYear)
        .options(
            selectinload(TaxYear.member),
            selectinload(TaxYear.documents).selectinload(TaxDocument.category),
            selectinload(TaxYear.documents).selectinload(TaxDocument.document),
        )
        .where(TaxYear.id == tax_year_id)
    )
    if tax_year is None:
        raise not_found("Raccolta fiscale")
    return tax_year


# --------------------------------------------------------- categorie fiscali
@router.get("/tax-categories", response_model=list[TaxCategoryRead], summary="Categorie fiscali")
def list_tax_categories(db: DbSession, user: CurrentUser, include_inactive: bool = False):
    stmt = select(TaxCategory).order_by(TaxCategory.position, TaxCategory.code)
    if not include_inactive:
        stmt = stmt.where(TaxCategory.is_active.is_(True))
    return db.scalars(stmt).all()


@router.post(
    "/tax-categories",
    response_model=TaxCategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una categoria fiscale",
)
def create_tax_category(
    payload: TaxCategoryCreate, request: Request, db: DbSession, admin: AdminUser
):
    if db.scalar(select(TaxCategory).where(TaxCategory.code == payload.code)):
        raise bad_request(f"Esiste gia' una categoria con codice {payload.code}.")

    highest = db.scalar(select(func.max(TaxCategory.position))) or 0
    category = TaxCategory(**payload.model_dump(), position=highest + 1)
    db.add(category)
    audit.record(
        db,
        AuditAction.CREATE,
        user=admin,
        entity_type="tax_category",
        summary=f"Categoria fiscale creata: {payload.code}",
        request=request,
    )
    db.commit()
    return category


@router.patch(
    "/tax-categories/{category_id}",
    response_model=TaxCategoryRead,
    summary="Aggiorna una categoria fiscale",
)
def update_tax_category(
    category_id: int,
    payload: TaxCategoryUpdate,
    request: Request,
    db: DbSession,
    admin: AdminUser,
):
    category = db.get(TaxCategory, category_id)
    if category is None:
        raise not_found("Categoria fiscale")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=admin,
        entity_type="tax_category",
        entity_id=category.id,
        summary=f"Categoria fiscale aggiornata: {category.code}",
        request=request,
    )
    db.commit()
    return category


@router.delete(
    "/tax-categories/{category_id}",
    response_model=Message,
    summary="Elimina o disattiva una categoria fiscale",
)
def delete_tax_category(category_id: int, db: DbSession, admin: AdminUser):
    category = db.get(TaxCategory, category_id)
    if category is None:
        raise not_found("Categoria fiscale")
    if category.is_system:
        raise bad_request("Le categorie standard non si eliminano: e' possibile solo disattivarle.")
    in_use = db.scalar(
        select(func.count(TaxDocument.id)).where(TaxDocument.category_id == category.id)
    )
    if in_use:
        category.is_active = False
        db.commit()
        return Message(detail="Categoria in uso: disattivata invece di essere eliminata.")

    db.delete(category)
    db.commit()
    return Message(detail="Categoria fiscale eliminata.")


# ---------------------------------------------------------- raccolte annuali
@router.get("/tax-years", response_model=list[TaxYearRead], summary="Raccolte fiscali")
def list_tax_years(
    db: DbSession, user: CurrentUser, member_id: int | None = None, year: int | None = None
):
    stmt = (
        select(TaxYear)
        .options(
            selectinload(TaxYear.member),
            selectinload(TaxYear.documents).selectinload(TaxDocument.category),
            selectinload(TaxYear.documents).selectinload(TaxDocument.document),
        )
        .order_by(TaxYear.year.desc(), TaxYear.member_id)
    )
    if member_id is not None:
        _check_member_access(db, user, member_id)
        stmt = stmt.where(TaxYear.member_id == member_id)
    if year is not None:
        stmt = stmt.where(TaxYear.year == year)

    rows = db.scalars(stmt).all()
    if member_id is None and not user.is_admin:
        rows = [
            r
            for r in rows
            if has_scope_access(db, user, "member", r.member_id, Permission.READ)
            and has_scope_access(db, user, "tax", r.member_id, Permission.READ)
        ]
    return [_tax_year_read(db, r) for r in rows]


@router.post(
    "/tax-years",
    response_model=TaxYearRead,
    status_code=status.HTTP_201_CREATED,
    summary="Apre una raccolta fiscale",
)
def create_tax_year(payload: TaxYearCreate, request: Request, db: DbSession, user: EditorUser):
    if db.get(FamilyMember, payload.member_id) is None:
        raise not_found("Familiare")
    _check_member_access(db, user, payload.member_id, Permission.EDIT)

    if db.scalar(
        select(TaxYear).where(TaxYear.member_id == payload.member_id, TaxYear.year == payload.year)
    ):
        raise bad_request(f"La raccolta {payload.year} per questo familiare esiste gia'.")

    tax_year = TaxYear(**payload.model_dump(), status=TaxCollectionStatus.OPEN)
    db.add(tax_year)
    db.flush()
    db.refresh(tax_year)

    # Promemoria di consegna al commercialista.
    deadline_service.sync_tax_year(db, tax_year)
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="tax_year",
        entity_id=tax_year.id,
        summary=f"Raccolta fiscale aperta: anno {tax_year.year}",
        request=request,
    )
    db.commit()
    return _tax_year_read(db, _load_year(db, tax_year.id))


@router.get(
    "/tax/{member_id}/{year}",
    response_model=TaxYearDetail,
    summary="Raccolta fiscale di un familiare per anno",
)
def read_tax_collection(member_id: int, year: int, db: DbSession, user: CurrentUser):
    """Vista completa: documenti, totali per categoria e ultimo export."""
    _check_member_access(db, user, member_id)

    tax_year = db.scalar(
        select(TaxYear)
        .options(
            selectinload(TaxYear.member),
            selectinload(TaxYear.documents).selectinload(TaxDocument.category),
            selectinload(TaxYear.documents).selectinload(TaxDocument.document),
        )
        .where(TaxYear.member_id == member_id, TaxYear.year == year)
    )
    if tax_year is None:
        raise not_found(f"Raccolta fiscale {year}")

    detail = TaxYearDetail.model_validate(_tax_year_read(db, tax_year))
    detail.documents = [_tax_document_read(d) for d in tax_year.documents]

    grouped: dict[str, dict] = defaultdict(
        lambda: {"count": 0, "total": Decimal("0"), "to_verify": 0, "code": ""}
    )
    for tax_doc in tax_year.documents:
        bucket = grouped[tax_doc.category.name]
        bucket["code"] = tax_doc.category.code
        bucket["count"] += 1
        if tax_doc.amount is not None and tax_doc.is_exportable:
            bucket["total"] += Decimal(str(tax_doc.amount))
        if tax_doc.verification_status == TaxVerificationStatus.TO_CHECK:
            bucket["to_verify"] += 1
    detail.by_category = {
        name: {**values, "total": str(values["total"])}
        for name, values in sorted(grouped.items(), key=lambda kv: kv[1]["code"])
    }

    last_export = db.scalar(
        select(ExportJob)
        .where(ExportJob.tax_year_id == tax_year.id, ExportJob.status == ExportStatus.COMPLETED)
        .order_by(ExportJob.completed_at.desc())
        .limit(1)
    )
    if last_export is not None:
        detail.last_export = ExportJobRead.model_validate(last_export)
    return detail


@router.patch(
    "/tax-years/{tax_year_id}", response_model=TaxYearRead, summary="Aggiorna una raccolta"
)
def update_tax_year(
    tax_year_id: int, payload: TaxYearUpdate, request: Request, db: DbSession, user: EditorUser
):
    tax_year = _load_year(db, tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.EDIT)

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(tax_year, field, value)
    if changes.get("status") == TaxCollectionStatus.SUBMITTED and tax_year.submitted_at is None:
        tax_year.submitted_at = date.today()

    # Chiudere la raccolta rimuove il promemoria di consegna.
    deadline_service.sync_tax_year(db, tax_year)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="tax_year",
        entity_id=tax_year.id,
        summary=f"Raccolta {tax_year.year} aggiornata: stato {tax_year.status}",
        request=request,
    )
    db.commit()
    return _tax_year_read(db, _load_year(db, tax_year.id))


@router.delete("/tax-years/{tax_year_id}", response_model=Message, summary="Elimina una raccolta")
def delete_tax_year(tax_year_id: int, request: Request, db: DbSession, user: DeleterUser):
    tax_year = _load_year(db, tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.DELETE)
    if tax_year.documents:
        raise bad_request(
            f"La raccolta contiene {len(tax_year.documents)} documenti: "
            "rimuoverli prima di eliminarla."
        )

    year = tax_year.year
    deadline_service.remove_for_source(db, "tax", tax_year.id)
    db.delete(tax_year)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="tax_year",
        entity_id=tax_year_id,
        summary=f"Raccolta fiscale {year} eliminata",
        request=request,
    )
    db.commit()
    return Message(detail="Raccolta fiscale eliminata.")


# --------------------------------------------------------- documenti fiscali
@router.post(
    "/tax-years/{tax_year_id}/documents",
    response_model=TaxDocumentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Aggiunge un documento alla raccolta",
)
def add_tax_document(
    tax_year_id: int,
    payload: TaxDocumentCreate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    tax_year = _load_year(db, tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.EDIT)

    document = db.get(Document, payload.document_id)
    if document is None:
        raise not_found("Documento")
    category = db.get(TaxCategory, payload.category_id)
    if category is None:
        raise not_found("Categoria fiscale")

    if db.scalar(
        select(TaxDocument).where(
            TaxDocument.tax_year_id == tax_year_id,
            TaxDocument.document_id == payload.document_id,
        )
    ):
        raise bad_request("Il documento e' gia' presente in questa raccolta.")

    tax_doc = TaxDocument(
        tax_year_id=tax_year_id,
        **payload.model_dump(),
        verification_status=TaxVerificationStatus.TO_CHECK,
    )
    # Se la data non e' indicata si eredita dal documento sorgente.
    if tax_doc.document_date is None:
        tax_doc.document_date = document.document_date
    if tax_doc.amount is None:
        tax_doc.amount = document.amount
    if not tax_doc.issuer:
        tax_doc.issuer = document.issuer

    # L'appartenenza fiscale viene riportata anche sul documento originale,
    # cosi' la ricerca globale per anno funziona da tutte le sezioni.
    document.fiscal_year = document.fiscal_year or tax_year.year
    document.owner_member_id = document.owner_member_id or tax_year.member_id

    db.add(tax_doc)
    db.flush()
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="tax_document",
        entity_id=tax_doc.id,
        summary=f"Documento fiscale aggiunto ({category.code}) anno {tax_year.year}",
        request=request,
    )
    db.commit()
    db.refresh(tax_doc)
    return _tax_document_read(tax_doc)


@router.patch(
    "/tax-documents/{tax_document_id}",
    response_model=TaxDocumentRead,
    summary="Aggiorna un documento fiscale",
)
def update_tax_document(
    tax_document_id: int,
    payload: TaxDocumentUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    tax_doc = db.get(TaxDocument, tax_document_id)
    if tax_doc is None:
        raise not_found("Documento fiscale")
    tax_year = _load_year(db, tax_doc.tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.EDIT)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tax_doc, field, value)

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="tax_document",
        entity_id=tax_doc.id,
        summary=f"Documento fiscale aggiornato: {tax_doc.verification_status}",
        request=request,
    )
    db.commit()
    db.refresh(tax_doc)
    return _tax_document_read(tax_doc)


@router.delete(
    "/tax-documents/{tax_document_id}",
    response_model=Message,
    summary="Rimuove un documento dalla raccolta",
)
def remove_tax_document(tax_document_id: int, request: Request, db: DbSession, user: EditorUser):
    """Scollega il documento dalla raccolta; il file resta nell'archivio DMS."""
    tax_doc = db.get(TaxDocument, tax_document_id)
    if tax_doc is None:
        raise not_found("Documento fiscale")
    tax_year = _load_year(db, tax_doc.tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.EDIT)

    db.delete(tax_doc)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="tax_document",
        entity_id=tax_document_id,
        summary="Documento rimosso dalla raccolta fiscale",
        request=request,
    )
    db.commit()
    return Message(detail="Documento rimosso dalla raccolta. Il file resta in archivio.")


# ---------------------------------------------------- export commercialista
@router.get(
    "/tax-export/preview/{tax_year_id}",
    response_model=ExportPreview,
    summary="Anteprima export (step 3 del wizard)",
)
def preview_export(tax_year_id: int, db: DbSession, user: CurrentUser):
    tax_year = _load_year(db, tax_year_id)
    _check_member_access(db, user, tax_year.member_id)
    return tax_export.preview_export(db, tax_year_id)


@router.post(
    "/tax-export",
    response_model=ExportJobRead,
    status_code=status.HTTP_201_CREATED,
    summary="Genera lo ZIP per il commercialista",
)
def create_export(payload: ExportRequest, request: Request, db: DbSession, user: ExporterUser):
    tax_year = _load_year(db, payload.tax_year_id)
    _check_member_access(db, user, tax_year.member_id, Permission.EXPORT)

    if not any(d.is_exportable for d in tax_year.documents):
        raise bad_request(
            "Nessun documento esportabile: tutti sono esclusi o la raccolta e' vuota."
        )

    try:
        job = tax_export.generate_export(db, payload.tax_year_id, requested_by=user)
    except tax_export.ExportError as exc:
        db.commit()  # conserva il job fallito, utile per la diagnosi
        raise bad_request(str(exc)) from exc

    audit.record(
        db,
        AuditAction.EXPORT,
        user=user,
        entity_type="export_job",
        entity_id=job.id,
        summary=f"Export fiscale {job.year}: {job.document_count} documenti",
        details={"sha256": job.sha256, "size": job.size_bytes},
        request=request,
    )
    db.commit()

    result = ExportJobRead.model_validate(job)
    result.member_name = tax_year.member.display_name if tax_year.member else None
    return result


@router.get("/tax-export", response_model=list[ExportJobRead], summary="Storico export")
def list_exports(db: DbSession, user: CurrentUser, member_id: int | None = None):
    stmt = (
        select(ExportJob)
        .options(selectinload(ExportJob.member))
        .order_by(ExportJob.created_at.desc())
        .limit(100)
    )
    if member_id is not None:
        _check_member_access(db, user, member_id)
        stmt = stmt.where(ExportJob.member_id == member_id)

    results = []
    for job in db.scalars(stmt).all():
        if (
            not user.is_admin
            and job.member_id is not None
            and not has_scope_access(db, user, "tax", job.member_id, Permission.READ)
        ):
            continue
        data = ExportJobRead.model_validate(job)
        data.member_name = job.member.display_name if job.member else None
        results.append(data)
    return results


@router.get("/tax-export/{export_uid}/download", summary="Scarica lo ZIP generato")
def download_export(export_uid: str, request: Request, db: DbSession, user: ExporterUser):
    job = db.scalar(select(ExportJob).where(ExportJob.uid == export_uid))
    if job is None:
        raise not_found("Export")
    if job.member_id is not None:
        _check_member_access(db, user, job.member_id, Permission.EXPORT)
    if job.status != ExportStatus.COMPLETED or not job.relative_path:
        raise bad_request(
            "Export non disponibile: potrebbe essere scaduto o non completato. "
            "Rigenerarlo dalla sezione fiscale."
        )

    try:
        path = tax_export.export_path(job.relative_path)
    except tax_export.ExportError as exc:
        raise bad_request(str(exc)) from exc
    if not path.exists():
        job.status = ExportStatus.EXPIRED
        db.commit()
        raise not_found("File dell'export")

    audit.record(
        db,
        AuditAction.EXPORT,
        user=user,
        entity_type="export_job",
        entity_id=job.id,
        summary=f"Export scaricato: {job.filename}",
        request=request,
    )
    db.commit()

    filename = job.filename or f"export-{job.uid}.zip"
    return Response(
        content=path.read_bytes(),
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
            ),
            "Cache-Control": "private, no-store",
            # Consente al client di verificare l'integrita' del pacchetto.
            "X-Content-SHA256": job.sha256 or "",
        },
    )


@router.delete("/tax-export/{export_uid}", response_model=Message, summary="Elimina un export")
def delete_export(export_uid: str, request: Request, db: DbSession, user: ExporterUser):
    job = db.scalar(select(ExportJob).where(ExportJob.uid == export_uid))
    if job is None:
        raise not_found("Export")
    if job.member_id is not None:
        _check_member_access(db, user, job.member_id, Permission.EXPORT)

    if job.relative_path:
        with contextlib.suppress(tax_export.ExportError, OSError):
            tax_export.export_path(job.relative_path).unlink(missing_ok=True)
    job.status = ExportStatus.EXPIRED
    job.relative_path = None
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="export_job",
        entity_id=job.id,
        summary="Export eliminato",
        request=request,
    )
    db.commit()
    return Message(detail="Export eliminato dal disco.")
