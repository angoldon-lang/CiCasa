"""DMS: upload, ricerca globale, anteprima, download, versioning."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    CurrentUser,
    DbSession,
    DeleterUser,
    EditorUser,
    UploaderUser,
    bad_request,
    forbidden,
    not_found,
)
from app.core.config import settings
from app.core.crypto import DecryptionError
from app.core.logging import get_logger
from app.models.document import Document, DocumentCategory, DocumentVersion, FileBlob, Tag
from app.models.enums import AuditAction, DataClass, DeadlineSource, Permission
from app.models.property import Property
from app.models.user import FamilyMember
from app.schemas.common import Message, Page
from app.schemas.document import (
    BlobRead,
    DocumentMetadata,
    DocumentRead,
    DocumentUpdate,
    TagCreate,
    TagRead,
    UploadResult,
)
from app.services import audit, previews, storage
from app.services import categories as category_service
from app.services import deadlines as deadline_service
from app.services.permissions import (
    accessible_scope_ids,
    can_access_data_class,
    can_access_document,
    has_scope_access,
)

logger = get_logger(__name__)
router = APIRouter(tags=["Documenti"])


# ------------------------------------------------------------------ helper
def _to_read(document: Document) -> DocumentRead:
    data = DocumentRead.model_validate(document)
    if document.category is not None:
        data.category_path = document.category.path
    if document.property is not None:
        data.property_name = document.property.name
    if document.owner_member is not None:
        data.owner_member_name = document.owner_member.display_name
    if document.blob is not None:
        data.file = BlobRead(
            original_filename=document.blob.original_filename,
            mime_type=document.blob.mime_type,
            size_bytes=document.blob.size_bytes,
            sha256=document.blob.sha256,
            is_encrypted=document.blob.is_encrypted,
            has_preview=bool(document.blob.preview_path),
        )
    return data


def _load(db: DbSession, document_id: int) -> Document:
    document = db.scalar(
        select(Document)
        .options(
            selectinload(Document.blob),
            selectinload(Document.category),
            selectinload(Document.property),
            selectinload(Document.owner_member),
            selectinload(Document.tags),
        )
        .where(Document.id == document_id)
    )
    if document is None:
        raise not_found("Documento")
    return document


def _resolve_tags(db: DbSession, names: list[str]) -> list[Tag]:
    """Recupera o crea i tag indicati per nome."""
    tags: list[Tag] = []
    for raw in names:
        name = raw.strip()
        if not name:
            continue
        slug = category_service.slugify(name)
        tag = db.scalar(select(Tag).where(Tag.slug == slug))
        if tag is None:
            tag = Tag(name=name, slug=slug)
            db.add(tag)
            db.flush()
        tags.append(tag)
    return tags


def _check_scope(db: DbSession, user, meta_property_id, meta_member_id, meta_category_id) -> None:
    if meta_property_id is not None:
        if db.get(Property, meta_property_id) is None:
            raise bad_request("Abitazione indicata inesistente.")
        if not has_scope_access(db, user, "property", meta_property_id, Permission.UPLOAD):
            raise forbidden("Non puoi caricare documenti per questa abitazione.")
    if meta_member_id is not None:
        if db.get(FamilyMember, meta_member_id) is None:
            raise bad_request("Familiare indicato inesistente.")
        if not has_scope_access(db, user, "member", meta_member_id, Permission.UPLOAD):
            raise forbidden("Non puoi caricare documenti per questo familiare.")
    if meta_category_id is not None and not has_scope_access(
        db, user, "category", meta_category_id, Permission.UPLOAD
    ):
        raise forbidden("Non puoi caricare documenti in questa categoria.")


# ------------------------------------------------------------------- upload
@router.post(
    "/documents/upload",
    response_model=UploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Carica un documento (PDF o foto)",
)
async def upload_document(
    request: Request,
    db: DbSession,
    user: UploaderUser,
    file: Annotated[UploadFile, File(description="PDF, immagine o documento d'ufficio")],
    metadata: Annotated[
        str | None,
        Form(description="Metadati del documento in formato JSON (schema DocumentMetadata)"),
    ] = None,
):
    """Endpoint unico di caricamento, usato sia da desktop sia da fotocamera iPhone.

    I metadati viaggiano come campo JSON nello stesso multipart del file, cosi'
    che l'upload da mobile resti una sola richiesta.
    """
    try:
        meta = DocumentMetadata.model_validate_json(metadata) if metadata else DocumentMetadata()
    except ValueError as exc:
        raise bad_request(f"Metadati non validi: {exc}") from exc

    if not can_access_data_class(user, meta.data_class):
        raise forbidden("Non sei autorizzato a caricare documenti di questa classe.")
    _check_scope(db, user, meta.property_id, meta.owner_member_id, meta.category_id)

    if meta.category_id is not None and db.get(DocumentCategory, meta.category_id) is None:
        raise bad_request("Categoria indicata inesistente.")

    # Lettura con tetto massimo: si evita di riempire la RAM del NAS con un
    # upload malformato che dichiara una dimensione e ne invia un'altra.
    content = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if not content:
        raise bad_request("Il file caricato e' vuoto.")
    if len(content) > settings.max_upload_bytes:
        raise bad_request(
            f"File troppo grande: il limite configurato e' {settings.max_upload_mb} MB."
        )

    mime_type = storage.guess_mime_type(file.filename or "documento", file.content_type)
    if not storage.is_allowed_mime(mime_type):
        raise bad_request(
            f"Tipo di file non ammesso: {mime_type}. "
            "Sono accettati PDF, immagini e documenti d'ufficio."
        )

    stored = storage.save_bytes(
        content,
        original_filename=file.filename or "documento",
        mime_type=mime_type,
        data_class=meta.data_class,
        document_date=meta.document_date,
    )

    # Rilevamento duplicati sull'hash del contenuto in chiaro.
    duplicate = db.scalar(
        select(Document)
        .join(FileBlob, Document.blob_id == FileBlob.id)
        .where(FileBlob.sha256 == stored.sha256)
        .limit(1)
    )

    blob = FileBlob(
        uid=stored.uid,
        relative_path=stored.relative_path,
        original_filename=stored.original_filename,
        mime_type=stored.mime_type,
        sha256=stored.sha256,
        size_bytes=stored.size_bytes,
        is_encrypted=stored.is_encrypted,
        wrapped_key=stored.wrapped_key,
        nonce=stored.nonce,
    )
    db.add(blob)
    db.flush()

    if settings.enable_previews:
        blob.preview_path = previews.generate_for_blob(blob)

    document = Document(
        uid=uuid.uuid4().hex,
        title=meta.title or stored.original_filename,
        description=meta.description,
        blob_id=blob.id,
        category_id=meta.category_id,
        property_id=meta.property_id,
        owner_member_id=meta.owner_member_id,
        uploaded_by_id=user.id,
        document_date=meta.document_date,
        fiscal_year=meta.fiscal_year or (meta.document_date.year if meta.document_date else None),
        amount=meta.amount,
        issuer=meta.issuer,
        data_class=meta.data_class,
        is_duplicate=duplicate is not None,
    )
    document.tags = _resolve_tags(db, meta.tags)
    db.add(document)
    db.flush()

    if meta.expires_at:
        deadline_service.sync_document_expiry(db, document, meta.expires_at)
        document.extra_metadata = {
            **(document.extra_metadata or {}),
            "expires_at": meta.expires_at.isoformat(),
        }

    audit.record(
        db,
        AuditAction.UPLOAD,
        user=user,
        entity_type="document",
        entity_id=document.id,
        summary=f"Documento caricato: {document.title}",
        details={"mime": mime_type, "size": stored.size_bytes, "encrypted": stored.is_encrypted},
        request=request,
    )
    db.commit()

    document = _load(db, document.id)
    return UploadResult(
        document=_to_read(document),
        duplicate_of=duplicate.id if duplicate else None,
        warning=(
            "Un documento con contenuto identico e' gia' presente in archivio."
            if duplicate
            else None
        ),
    )


# ------------------------------------------------------------------ ricerca
@router.get("/documents", response_model=Page[DocumentRead], summary="Ricerca globale documenti")
def search_documents(
    db: DbSession,
    user: CurrentUser,
    q: str | None = Query(default=None, description="Testo su titolo, descrizione, emittente, OCR"),
    category_id: int | None = None,
    include_subcategories: bool = True,
    property_id: int | None = None,
    owner_member_id: int | None = None,
    fiscal_year: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    tags: Annotated[list[str] | None, Query()] = None,
    data_class: DataClass | None = None,
    is_archived: bool | None = False,
    sort: str = Query(default="recent", pattern="^(recent|date|title|size)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    stmt = select(Document).join(FileBlob, Document.blob_id == FileBlob.id)

    # Filtro di sicurezza: si vedono solo le classi di dato consentite al ruolo.
    stmt = stmt.where(Document.data_class.in_([str(dc) for dc in user.allowed_data_classes()]))
    allowed_properties = accessible_scope_ids(db, user, "property", Permission.READ)
    if allowed_properties is not None:
        stmt = stmt.where(
            or_(Document.property_id.is_(None), Document.property_id.in_(allowed_properties))
        )
    allowed_members = accessible_scope_ids(db, user, "member", Permission.READ)
    if allowed_members is not None:
        stmt = stmt.where(
            or_(Document.owner_member_id.is_(None), Document.owner_member_id.in_(allowed_members))
        )

    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                Document.title.ilike(pattern),
                Document.description.ilike(pattern),
                Document.issuer.ilike(pattern),
                Document.ocr_text.ilike(pattern),
                FileBlob.original_filename.ilike(pattern),
            )
        )
    if category_id is not None:
        ids = (
            category_service.descendant_ids(db, category_id)
            if include_subcategories
            else [category_id]
        )
        stmt = stmt.where(Document.category_id.in_(ids or [category_id]))
    if property_id is not None:
        stmt = stmt.where(Document.property_id == property_id)
    if owner_member_id is not None:
        stmt = stmt.where(Document.owner_member_id == owner_member_id)
    if fiscal_year is not None:
        stmt = stmt.where(Document.fiscal_year == fiscal_year)
    if date_from is not None:
        stmt = stmt.where(Document.document_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Document.document_date <= date_to)
    if data_class is not None:
        stmt = stmt.where(Document.data_class == data_class)
    if is_archived is not None:
        stmt = stmt.where(Document.is_archived.is_(is_archived))
    if tags:
        slugs = [category_service.slugify(t) for t in tags]
        # Un documento deve avere TUTTI i tag richiesti.
        for slug in slugs:
            stmt = stmt.where(Document.tags.any(Tag.slug == slug))

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    order = {
        "recent": Document.created_at.desc(),
        "date": Document.document_date.desc().nullslast(),
        "title": Document.title.asc(),
        "size": FileBlob.size_bytes.desc(),
    }[sort]

    rows = db.scalars(
        stmt.options(
            selectinload(Document.blob),
            selectinload(Document.category),
            selectinload(Document.property),
            selectinload(Document.owner_member),
            selectinload(Document.tags),
        )
        .order_by(order, Document.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return Page.build([_to_read(d) for d in rows], total, page, page_size)


@router.get("/documents/{document_id}", response_model=DocumentRead, summary="Dettaglio documento")
def read_document(document_id: int, db: DbSession, user: CurrentUser):
    document = _load(db, document_id)
    if not can_access_document(db, user, document):
        raise forbidden("Non hai accesso a questo documento.")
    return _to_read(document)


@router.patch(
    "/documents/{document_id}", response_model=DocumentRead, summary="Aggiorna i metadati"
)
def update_document(
    document_id: int,
    payload: DocumentUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    document = _load(db, document_id)
    if not can_access_document(db, user, document, Permission.EDIT):
        raise forbidden("Non hai i permessi per modificare questo documento.")

    changes = payload.model_dump(exclude_unset=True, exclude={"tags", "expires_at"})
    if "data_class" in changes and not can_access_data_class(user, changes["data_class"]):
        raise forbidden("Non puoi assegnare questa classe di dato.")
    for field, value in changes.items():
        setattr(document, field, value)

    if payload.tags is not None:
        document.tags = _resolve_tags(db, payload.tags)

    if "expires_at" in payload.model_fields_set:
        deadline_service.sync_document_expiry(db, document, payload.expires_at)
        metadata = dict(document.extra_metadata or {})
        if payload.expires_at:
            metadata["expires_at"] = payload.expires_at.isoformat()
        else:
            metadata.pop("expires_at", None)
        document.extra_metadata = metadata or None

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="document",
        entity_id=document.id,
        summary=f"Metadati aggiornati: {document.title}",
        request=request,
    )
    db.commit()
    return _to_read(_load(db, document.id))


@router.get("/documents/{document_id}/download", summary="Scarica il documento originale")
def download_document(document_id: int, request: Request, db: DbSession, user: CurrentUser):
    document = _load(db, document_id)
    if not can_access_document(db, user, document):
        raise forbidden("Non hai accesso a questo documento.")

    blob = document.blob
    try:
        content = storage.read_bytes(
            blob.relative_path, blob.is_encrypted, blob.wrapped_key, blob.nonce
        )
    except DecryptionError as exc:
        raise bad_request(str(exc)) from exc
    except storage.StorageError as exc:
        raise not_found("File del documento") from exc

    audit.record(
        db,
        AuditAction.DOWNLOAD,
        user=user,
        entity_type="document",
        entity_id=document.id,
        summary=f"Documento scaricato: {document.title}",
        request=request,
    )
    db.commit()

    # `filename*` in formato RFC 5987: i nomi con accenti restano leggibili.
    disposition = (
        f'attachment; filename="{blob.original_filename}"; '
        f"filename*=UTF-8''{quote(blob.original_filename)}"
    )
    return Response(
        content=content,
        media_type=blob.mime_type,
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(len(content)),
            # I documenti sono personali: mai in cache condivisa.
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/documents/{document_id}/preview", summary="Anteprima del documento")
def document_preview(document_id: int, db: DbSession, user: CurrentUser):
    """Restituisce la miniatura WebP, generandola al volo se manca."""
    document = _load(db, document_id)
    if not can_access_document(db, user, document):
        raise forbidden("Non hai accesso a questo documento.")

    blob = document.blob
    content = previews.read_preview(blob.preview_path) if blob.preview_path else None

    if content is None and settings.enable_previews and previews.can_preview(blob.mime_type):
        generated = previews.generate_for_blob(blob)
        if generated:
            blob.preview_path = generated
            db.commit()
            content = previews.read_preview(generated)

    if content is None:
        raise not_found("Anteprima")

    return Response(
        content=content,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post(
    "/documents/{document_id}/replace",
    response_model=DocumentRead,
    summary="Sostituisce il file conservando la versione precedente",
)
async def replace_document(
    document_id: int,
    request: Request,
    db: DbSession,
    user: EditorUser,
    file: Annotated[UploadFile, File()],
    note: Annotated[str | None, Form()] = None,
):
    document = _load(db, document_id)
    if not can_access_document(db, user, document, Permission.EDIT):
        raise forbidden("Non hai i permessi per modificare questo documento.")

    content = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if not content:
        raise bad_request("Il file caricato e' vuoto.")
    if len(content) > settings.max_upload_bytes:
        raise bad_request(f"File troppo grande (max {settings.max_upload_mb} MB).")

    mime_type = storage.guess_mime_type(file.filename or "documento", file.content_type)
    if not storage.is_allowed_mime(mime_type):
        raise bad_request(f"Tipo di file non ammesso: {mime_type}.")

    stored = storage.save_bytes(
        content,
        original_filename=file.filename or "documento",
        mime_type=mime_type,
        data_class=document.data_class,
        document_date=document.document_date,
    )
    new_blob = FileBlob(
        uid=stored.uid,
        relative_path=stored.relative_path,
        original_filename=stored.original_filename,
        mime_type=stored.mime_type,
        sha256=stored.sha256,
        size_bytes=stored.size_bytes,
        is_encrypted=stored.is_encrypted,
        wrapped_key=stored.wrapped_key,
        nonce=stored.nonce,
    )
    db.add(new_blob)
    db.flush()
    if settings.enable_previews:
        new_blob.preview_path = previews.generate_for_blob(new_blob)

    # La versione precedente resta consultabile: nessun file viene sovrascritto.
    db.add(
        DocumentVersion(
            document_id=document.id,
            blob_id=document.blob_id,
            version=document.version,
            replaced_by_id=user.id,
            note=note,
        )
    )
    document.blob_id = new_blob.id
    document.version += 1

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="document",
        entity_id=document.id,
        summary=f"File sostituito (versione {document.version})",
        request=request,
    )
    db.commit()
    return _to_read(_load(db, document.id))


@router.get(
    "/documents/{document_id}/versions",
    response_model=list[dict],
    summary="Versioni precedenti del documento",
)
def list_versions(document_id: int, db: DbSession, user: CurrentUser):
    document = _load(db, document_id)
    if not can_access_document(db, user, document):
        raise forbidden("Non hai accesso a questo documento.")
    versions = db.scalars(
        select(DocumentVersion)
        .options(selectinload(DocumentVersion.blob))
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version.desc())
    ).all()
    return [
        {
            "id": v.id,
            "version": v.version,
            "filename": v.blob.original_filename if v.blob else None,
            "size_bytes": v.blob.size_bytes if v.blob else None,
            "note": v.note,
            "created_at": v.created_at,
        }
        for v in versions
    ]


@router.delete(
    "/documents/{document_id}", response_model=Message, summary="Elimina o archivia un documento"
)
def delete_document(
    document_id: int, request: Request, db: DbSession, user: DeleterUser, hard: bool = False
):
    document = _load(db, document_id)
    if not can_access_document(db, user, document, Permission.DELETE):
        raise forbidden("Non hai i permessi per eliminare questo documento.")

    title = document.title

    if not hard:
        document.is_archived = True
        audit.record(
            db,
            AuditAction.UPDATE,
            user=user,
            entity_type="document",
            entity_id=document.id,
            summary=f"Documento archiviato: {title}",
            request=request,
        )
        db.commit()
        return Message(detail="Documento archiviato.")

    blob = document.blob
    # Il blob puo' essere condiviso da piu' documenti (versioni, duplicati):
    # si cancella dal disco solo quando nessun altro lo referenzia.
    versions = db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == document.id)
    ).all()
    version_blob_ids = {v.blob_id for v in versions}

    deadline_service.remove_for_source(db, DeadlineSource.DOCUMENT, document.id)
    db.delete(document)
    db.flush()

    for blob_id in {blob.id, *version_blob_ids}:
        candidate = db.get(FileBlob, blob_id)
        if candidate is None:
            continue
        still_used = (
            db.scalar(select(func.count(Document.id)).where(Document.blob_id == blob_id)) or 0
        )
        still_versioned = (
            db.scalar(
                select(func.count(DocumentVersion.id)).where(DocumentVersion.blob_id == blob_id)
            )
            or 0
        )
        if still_used == 0 and still_versioned == 0:
            storage.delete_file(candidate.relative_path)
            previews.delete_preview(candidate.preview_path)
            db.delete(candidate)

    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="document",
        entity_id=document_id,
        summary=f"Documento eliminato: {title}",
        request=request,
    )
    db.commit()
    return Message(detail="Documento eliminato definitivamente.")


# ---------------------------------------------------------------------- tag
@router.get("/tags", response_model=list[TagRead], summary="Elenco tag")
def list_tags(db: DbSession, user: CurrentUser):
    return db.scalars(select(Tag).order_by(Tag.name)).all()


@router.post(
    "/tags", response_model=TagRead, status_code=status.HTTP_201_CREATED, summary="Crea un tag"
)
def create_tag(payload: TagCreate, db: DbSession, user: EditorUser):
    slug = category_service.slugify(payload.name)
    if db.scalar(select(Tag).where(Tag.slug == slug)):
        raise bad_request("Esiste gia' un tag con questo nome.")
    tag = Tag(name=payload.name, slug=slug, color=payload.color)
    db.add(tag)
    db.commit()
    return tag


@router.delete("/tags/{tag_id}", response_model=Message, summary="Elimina un tag")
def delete_tag(tag_id: int, db: DbSession, user: DeleterUser):
    tag = db.get(Tag, tag_id)
    if tag is None:
        raise not_found("Tag")
    db.delete(tag)
    db.commit()
    return Message(detail="Tag eliminato.")
