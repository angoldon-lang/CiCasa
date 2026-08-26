"""Albero delle categorie documentali."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from sqlalchemy import func, select

from app.api.deps import AdminUser, CurrentUser, DbSession, bad_request, not_found
from app.models.document import Document, DocumentCategory
from app.models.enums import AuditAction
from app.schemas.common import Message
from app.schemas.document import CategoryCreate, CategoryNode, CategoryRead, CategoryUpdate
from app.services import audit
from app.services import categories as category_service

router = APIRouter(prefix="/categories", tags=["Categorie"])


def _document_counts(db: DbSession) -> dict[int, int]:
    rows = db.execute(
        select(Document.category_id, func.count(Document.id))
        .where(Document.category_id.is_not(None), Document.is_archived.is_(False))
        .group_by(Document.category_id)
    ).all()
    return dict(rows)


@router.get("", response_model=list[CategoryRead], summary="Elenco piatto delle categorie")
def list_categories(db: DbSession, user: CurrentUser):
    return db.scalars(select(DocumentCategory).order_by(DocumentCategory.path)).all()


@router.get("/tree", response_model=list[CategoryNode], summary="Albero delle categorie")
def category_tree(db: DbSession, user: CurrentUser):
    """Albero annidato con conteggio documenti, propagato ai nodi superiori."""
    return category_service.build_tree(db, _document_counts(db))


@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una categoria",
)
def create_category(payload: CategoryCreate, request: Request, db: DbSession, admin: AdminUser):
    try:
        category = category_service.create_category(
            db,
            name=payload.name,
            parent_id=payload.parent_id,
            data_class=payload.data_class,
            icon=payload.icon,
            description=payload.description,
        )
    except ValueError as exc:
        raise bad_request(str(exc)) from exc

    audit.record(
        db,
        AuditAction.CREATE,
        user=admin,
        entity_type="category",
        entity_id=category.id,
        summary=f"Categoria creata: {category.path}",
        request=request,
    )
    db.commit()
    return category


@router.patch("/{category_id}", response_model=CategoryRead, summary="Aggiorna una categoria")
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    request: Request,
    db: DbSession,
    admin: AdminUser,
):
    category = db.get(DocumentCategory, category_id)
    if category is None:
        raise not_found("Categoria")

    changes = payload.model_dump(exclude_unset=True)
    try:
        if changes.get("name"):
            category_service.rename_category(db, category, changes["name"])
        if "parent_id" in changes:
            category_service.move_category(db, category, changes["parent_id"])
    except ValueError as exc:
        raise bad_request(str(exc)) from exc

    for field in ("data_class", "icon", "description"):
        if field in changes:
            setattr(category, field, changes[field])

    audit.record(
        db,
        AuditAction.UPDATE,
        user=admin,
        entity_type="category",
        entity_id=category.id,
        summary=f"Categoria aggiornata: {category.path}",
        request=request,
    )
    db.commit()
    return category


@router.delete("/{category_id}", response_model=Message, summary="Elimina una categoria")
def delete_category(category_id: int, request: Request, db: DbSession, admin: AdminUser):
    category = db.get(DocumentCategory, category_id)
    if category is None:
        raise not_found("Categoria")

    allowed, reason = category_service.can_delete(db, category)
    if not allowed:
        raise bad_request(reason)

    path = category.path
    db.delete(category)
    audit.record(
        db,
        AuditAction.DELETE,
        user=admin,
        entity_type="category",
        entity_id=category_id,
        summary=f"Categoria eliminata: {path}",
        request=request,
    )
    db.commit()
    return Message(detail="Categoria eliminata.")
