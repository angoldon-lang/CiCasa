"""Modulo Famiglia: profili familiari e dati anagrafici."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from sqlalchemy import func, select

from app.api.deps import (
    CurrentUser,
    DbSession,
    DeleterUser,
    EditorUser,
    bad_request,
    not_found,
)
from app.core.crypto import DecryptionError, decrypt_text, encrypt_text
from app.models.deadline import Deadline
from app.models.document import Document
from app.models.enums import AuditAction, DeadlineStatus
from app.models.tax import TaxYear
from app.models.user import FamilyMember, User
from app.schemas.common import Message
from app.schemas.family import (
    FamilyMemberCreate,
    FamilyMemberDetail,
    FamilyMemberRead,
    FamilyMemberUpdate,
    TaxCodeReveal,
)
from app.services import audit

router = APIRouter(prefix="/family-members", tags=["Famiglia"])


def _to_read(member: FamilyMember, has_account: bool) -> FamilyMemberRead:
    data = FamilyMemberRead.model_validate(member)
    data.has_account = has_account
    return data


def _account_map(db: DbSession, member_ids: list[int]) -> set[int]:
    if not member_ids:
        return set()
    rows = db.scalars(
        select(User.family_member_id).where(User.family_member_id.in_(member_ids))
    ).all()
    return {r for r in rows if r is not None}


@router.get("", response_model=list[FamilyMemberRead], summary="Elenco dei familiari")
def list_members(db: DbSession, user: CurrentUser, include_inactive: bool = False):
    stmt = select(FamilyMember).order_by(FamilyMember.first_name, FamilyMember.last_name)
    if not include_inactive:
        stmt = stmt.where(FamilyMember.is_active.is_(True))
    members = list(db.scalars(stmt).all())
    with_account = _account_map(db, [m.id for m in members])
    return [_to_read(m, m.id in with_account) for m in members]


@router.post(
    "",
    response_model=FamilyMemberRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea un familiare",
)
def create_member(payload: FamilyMemberCreate, request: Request, db: DbSession, user: EditorUser):
    data = payload.model_dump(exclude={"tax_code"})
    member = FamilyMember(**data)

    if payload.tax_code:
        # Il codice fiscale e' un dato personale: in chiaro restano solo le
        # ultime 4 cifre, sufficienti a riconoscere il record nelle liste.
        member.tax_code_encrypted = encrypt_text(payload.tax_code)
        member.tax_code_hint = payload.tax_code[-4:]

    db.add(member)
    db.flush()
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="family_member",
        entity_id=member.id,
        summary=f"Familiare creato: {member.display_name}",
        request=request,
    )
    db.commit()
    return _to_read(member, False)


@router.get("/{member_id}", response_model=FamilyMemberDetail, summary="Dettaglio familiare")
def read_member(member_id: int, db: DbSession, user: CurrentUser):
    member = db.get(FamilyMember, member_id)
    if member is None:
        raise not_found("Familiare")

    detail = FamilyMemberDetail.model_validate(member)
    detail.has_account = bool(_account_map(db, [member.id]))
    detail.document_count = int(
        db.scalar(select(func.count(Document.id)).where(Document.owner_member_id == member.id)) or 0
    )
    detail.open_deadlines = int(
        db.scalar(
            select(func.count(Deadline.id)).where(
                Deadline.member_id == member.id, Deadline.status == DeadlineStatus.OPEN
            )
        )
        or 0
    )
    detail.tax_years = sorted(
        db.scalars(select(TaxYear.year).where(TaxYear.member_id == member.id)).all(),
        reverse=True,
    )
    return detail


@router.patch("/{member_id}", response_model=FamilyMemberRead, summary="Aggiorna un familiare")
def update_member(
    member_id: int,
    payload: FamilyMemberUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    member = db.get(FamilyMember, member_id)
    if member is None:
        raise not_found("Familiare")

    changes = payload.model_dump(exclude_unset=True, exclude={"tax_code"})
    for field, value in changes.items():
        setattr(member, field, value)

    if "tax_code" in payload.model_fields_set:
        if payload.tax_code:
            cleaned = payload.tax_code.strip().upper().replace(" ", "")
            if len(cleaned) != 16 or not cleaned.isalnum():
                raise bad_request("Il codice fiscale deve avere 16 caratteri alfanumerici.")
            member.tax_code_encrypted = encrypt_text(cleaned)
            member.tax_code_hint = cleaned[-4:]
        else:
            member.tax_code_encrypted = None
            member.tax_code_hint = None

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="family_member",
        entity_id=member.id,
        summary=f"Familiare aggiornato: {member.display_name}",
        request=request,
    )
    db.commit()
    return _to_read(member, bool(_account_map(db, [member.id])))


@router.get(
    "/{member_id}/tax-code",
    response_model=TaxCodeReveal,
    summary="Mostra il codice fiscale in chiaro",
)
def reveal_tax_code(member_id: int, request: Request, db: DbSession, user: CurrentUser):
    """Accesso esplicito a un dato personale: sempre registrato nell'audit."""
    member = db.get(FamilyMember, member_id)
    if member is None:
        raise not_found("Familiare")
    if not member.tax_code_encrypted:
        raise not_found("Codice fiscale")
    if not (user.is_admin or user.family_member_id == member_id):
        raise bad_request(
            "Solo l'amministratore o il diretto interessato possono vedere il codice fiscale."
        )

    try:
        tax_code = decrypt_text(member.tax_code_encrypted)
    except DecryptionError as exc:
        raise bad_request(str(exc)) from exc

    audit.record(
        db,
        AuditAction.DOWNLOAD,
        user=user,
        entity_type="family_member",
        entity_id=member.id,
        summary="Codice fiscale consultato",
        request=request,
    )
    db.commit()
    return TaxCodeReveal(member_id=member.id, tax_code=tax_code)


@router.delete("/{member_id}", response_model=Message, summary="Disattiva un familiare")
def deactivate_member(
    member_id: int, request: Request, db: DbSession, user: DeleterUser, hard: bool = False
):
    member = db.get(FamilyMember, member_id)
    if member is None:
        raise not_found("Familiare")

    if hard:
        # La cancellazione definitiva e' ammessa solo se non resta nulla
        # collegato: altrimenti si perderebbe la tracciabilita' dei documenti.
        if not user.is_admin:
            raise bad_request("La cancellazione definitiva richiede il ruolo di amministratore.")
        documents = db.scalar(
            select(func.count(Document.id)).where(Document.owner_member_id == member.id)
        )
        tax_years = db.scalar(select(func.count(TaxYear.id)).where(TaxYear.member_id == member.id))
        if documents or tax_years:
            raise bad_request(
                "Il familiare ha documenti o raccolte fiscali collegate: "
                "disattivarlo invece di eliminarlo."
            )
        db.delete(member)
        audit.record(
            db,
            AuditAction.DELETE,
            user=user,
            entity_type="family_member",
            entity_id=member_id,
            summary="Familiare eliminato",
            request=request,
        )
        db.commit()
        return Message(detail="Familiare eliminato.")

    member.is_active = False
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="family_member",
        entity_id=member.id,
        summary="Familiare disattivato",
        request=request,
    )
    db.commit()
    return Message(detail="Familiare disattivato.")
