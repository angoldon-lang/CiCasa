"""Modulo Casa: abitazioni, utenze, condominio."""

from __future__ import annotations

from datetime import date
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
    forbidden,
    not_found,
)
from app.models.deadline import Deadline
from app.models.document import Document
from app.models.enums import (
    AuditAction,
    DeadlineSource,
    DeadlineStatus,
    PaymentStatus,
    Permission,
    UtilityType,
)
from app.models.property import (
    CondoItem,
    DeviceAsset,
    Property,
    PropertyOccupant,
    UtilityBill,
    UtilityContract,
)
from app.models.user import FamilyMember
from app.schemas.common import Message, Page
from app.schemas.property import (
    CondoItemCreate,
    CondoItemRead,
    CondoItemUpdate,
    OccupantRead,
    PropertyCreate,
    PropertyDetail,
    PropertyRead,
    PropertyUpdate,
    UtilityBillCreate,
    UtilityBillRead,
    UtilityBillUpdate,
    UtilityContractCreate,
    UtilityContractRead,
    UtilityContractUpdate,
)
from app.services import audit
from app.services import deadlines as deadline_service
from app.services.permissions import accessible_scope_ids, has_scope_access

router = APIRouter(tags=["Case"])


# ------------------------------------------------------------------ helper
def _get_property(db: DbSession, property_id: int, user, permission=Permission.READ) -> Property:
    prop = db.get(Property, property_id)
    if prop is None:
        raise not_found("Abitazione")
    if not has_scope_access(db, user, "property", property_id, permission):
        raise forbidden("Non hai accesso a questa abitazione.")
    return prop


def _visible_property_ids(db: DbSession, user) -> list[int] | None:
    return accessible_scope_ids(db, user, "property", Permission.READ)


# -------------------------------------------------------------------- case
@router.get("/properties", response_model=list[PropertyRead], summary="Elenco abitazioni")
def list_properties(db: DbSession, user: CurrentUser, include_archived: bool = False):
    stmt = select(Property).order_by(Property.name)
    if not include_archived:
        stmt = stmt.where(Property.is_archived.is_(False))
    allowed = _visible_property_ids(db, user)
    if allowed is not None:
        stmt = stmt.where(Property.id.in_(allowed))
    return db.scalars(stmt).all()


@router.post(
    "/properties",
    response_model=PropertyRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea un'abitazione",
)
def create_property(payload: PropertyCreate, request: Request, db: DbSession, user: EditorUser):
    data = payload.model_dump(exclude={"occupant_ids"})
    prop = Property(**data)
    db.add(prop)
    db.flush()

    for member_id in payload.occupant_ids:
        if db.get(FamilyMember, member_id) is None:
            raise bad_request(f"Familiare {member_id} inesistente.")
        db.add(PropertyOccupant(property_id=prop.id, member_id=member_id))

    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="property",
        entity_id=prop.id,
        summary=f"Abitazione creata: {prop.name}",
        request=request,
    )
    db.commit()
    return prop


@router.get(
    "/properties/{property_id}", response_model=PropertyDetail, summary="Dettaglio abitazione"
)
def read_property(property_id: int, db: DbSession, user: CurrentUser):
    prop = _get_property(db, property_id, user)

    detail = PropertyDetail.model_validate(prop)
    occupants = db.scalars(
        select(PropertyOccupant)
        .options(selectinload(PropertyOccupant.member))
        .where(PropertyOccupant.property_id == prop.id)
    ).all()
    detail.occupants = [
        OccupantRead(
            member_id=o.member_id,
            relation=o.relation,
            display_name=o.member.display_name if o.member else None,
        )
        for o in occupants
    ]
    detail.device_count = int(
        db.scalar(
            select(func.count(DeviceAsset.id)).where(
                DeviceAsset.property_id == prop.id, DeviceAsset.is_disposed.is_(False)
            )
        )
        or 0
    )
    detail.document_count = int(
        db.scalar(select(func.count(Document.id)).where(Document.property_id == prop.id)) or 0
    )
    detail.open_deadlines = int(
        db.scalar(
            select(func.count(Deadline.id)).where(
                Deadline.property_id == prop.id, Deadline.status == DeadlineStatus.OPEN
            )
        )
        or 0
    )
    year_start = date(date.today().year, 1, 1)
    detail.year_utilities_cost = Decimal(
        str(
            db.scalar(
                select(func.coalesce(func.sum(UtilityBill.amount), 0)).where(
                    UtilityBill.property_id == prop.id,
                    UtilityBill.period_start >= year_start,
                )
            )
            or 0
        )
    )
    return detail


@router.patch(
    "/properties/{property_id}", response_model=PropertyRead, summary="Aggiorna un'abitazione"
)
def update_property(
    property_id: int,
    payload: PropertyUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    prop = _get_property(db, property_id, user, Permission.EDIT)

    changes = payload.model_dump(exclude_unset=True, exclude={"occupant_ids"})
    for field, value in changes.items():
        setattr(prop, field, value)

    if payload.occupant_ids is not None:
        db.query(PropertyOccupant).filter(PropertyOccupant.property_id == prop.id).delete()
        for member_id in payload.occupant_ids:
            if db.get(FamilyMember, member_id) is None:
                raise bad_request(f"Familiare {member_id} inesistente.")
            db.add(PropertyOccupant(property_id=prop.id, member_id=member_id))

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="property",
        entity_id=prop.id,
        summary=f"Abitazione aggiornata: {prop.name}",
        request=request,
    )
    db.commit()
    return prop


@router.delete(
    "/properties/{property_id}", response_model=Message, summary="Archivia un'abitazione"
)
def archive_property(
    property_id: int, request: Request, db: DbSession, user: DeleterUser, hard: bool = False
):
    prop = _get_property(db, property_id, user, Permission.DELETE)

    if hard:
        if not user.is_admin:
            raise bad_request("La cancellazione definitiva richiede il ruolo di amministratore.")
        documents = db.scalar(
            select(func.count(Document.id)).where(Document.property_id == prop.id)
        )
        if documents:
            raise bad_request(
                f"L'abitazione ha {documents} documenti collegati: "
                "archiviarla invece di eliminarla."
            )
        name = prop.name
        db.delete(prop)
        audit.record(
            db,
            AuditAction.DELETE,
            user=user,
            entity_type="property",
            entity_id=property_id,
            summary=f"Abitazione eliminata: {name}",
            request=request,
        )
        db.commit()
        return Message(detail="Abitazione eliminata.")

    prop.is_archived = True
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="property",
        entity_id=prop.id,
        summary=f"Abitazione archiviata: {prop.name}",
        request=request,
    )
    db.commit()
    return Message(detail="Abitazione archiviata.")


# ------------------------------------------------------------------ contratti
@router.get(
    "/properties/{property_id}/utility-contracts",
    response_model=list[UtilityContractRead],
    summary="Contratti di fornitura",
)
def list_contracts(property_id: int, db: DbSession, user: CurrentUser):
    _get_property(db, property_id, user)
    return db.scalars(
        select(UtilityContract)
        .where(UtilityContract.property_id == property_id)
        .order_by(UtilityContract.utility_type)
    ).all()


@router.post(
    "/properties/{property_id}/utility-contracts",
    response_model=UtilityContractRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea un contratto di fornitura",
)
def create_contract(
    property_id: int,
    payload: UtilityContractCreate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    _get_property(db, property_id, user, Permission.EDIT)
    contract = UtilityContract(property_id=property_id, **payload.model_dump())
    db.add(contract)
    db.flush()

    # Il rinnovo contratto e' una scadenza a tutti gli effetti.
    if contract.renewal_date:
        deadline_service.upsert_auto_deadline(
            db,
            source_type=DeadlineSource.UTILITY,
            source_id=contract.id,
            source_key="contract_renewal",
            title=f"Rinnovo contratto {contract.supplier or contract.utility_type}",
            due_date=contract.renewal_date,
            property_id=property_id,
            reminder_offsets=[60, 30, 7],
        )

    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="utility_contract",
        entity_id=contract.id,
        summary="Contratto di fornitura creato",
        request=request,
    )
    db.commit()
    return contract


@router.patch(
    "/utility-contracts/{contract_id}",
    response_model=UtilityContractRead,
    summary="Aggiorna un contratto",
)
def update_contract(
    contract_id: int,
    payload: UtilityContractUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    contract = db.get(UtilityContract, contract_id)
    if contract is None:
        raise not_found("Contratto")
    _get_property(db, contract.property_id, user, Permission.EDIT)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(contract, field, value)

    deadline_service.upsert_auto_deadline(
        db,
        source_type=DeadlineSource.UTILITY,
        source_id=contract.id,
        source_key="contract_renewal",
        title=f"Rinnovo contratto {contract.supplier or contract.utility_type}",
        due_date=contract.renewal_date,
        property_id=contract.property_id,
        reminder_offsets=[60, 30, 7],
        obsolete=not contract.is_active or contract.renewal_date is None,
    )
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="utility_contract",
        entity_id=contract.id,
        summary="Contratto aggiornato",
        request=request,
    )
    db.commit()
    return contract


@router.delete(
    "/utility-contracts/{contract_id}", response_model=Message, summary="Elimina un contratto"
)
def delete_contract(contract_id: int, request: Request, db: DbSession, user: DeleterUser):
    contract = db.get(UtilityContract, contract_id)
    if contract is None:
        raise not_found("Contratto")
    _get_property(db, contract.property_id, user, Permission.DELETE)

    deadline_service.remove_for_source(db, DeadlineSource.UTILITY, contract.id)
    db.delete(contract)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="utility_contract",
        entity_id=contract_id,
        summary="Contratto eliminato",
        request=request,
    )
    db.commit()
    return Message(detail="Contratto eliminato.")


# -------------------------------------------------------------------- bollette
@router.get("/utility-bills", response_model=Page[UtilityBillRead], summary="Archivio bollette")
def list_bills(
    db: DbSession,
    user: CurrentUser,
    property_id: int | None = None,
    utility_type: UtilityType | None = None,
    supplier: str | None = None,
    payment_status: PaymentStatus | None = None,
    year: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    stmt = select(UtilityBill)
    allowed = _visible_property_ids(db, user)
    if allowed is not None:
        stmt = stmt.where(UtilityBill.property_id.in_(allowed))
    if property_id is not None:
        _get_property(db, property_id, user)
        stmt = stmt.where(UtilityBill.property_id == property_id)
    if utility_type is not None:
        stmt = stmt.where(UtilityBill.utility_type == utility_type)
    if supplier:
        stmt = stmt.where(UtilityBill.supplier.ilike(f"%{supplier}%"))
    if payment_status is not None:
        stmt = stmt.where(UtilityBill.payment_status == payment_status)
    if year is not None:
        stmt = stmt.where(
            UtilityBill.period_start >= date(year, 1, 1),
            UtilityBill.period_start <= date(year, 12, 31),
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(UtilityBill.due_date.desc().nullslast(), UtilityBill.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page.build([UtilityBillRead.model_validate(r) for r in rows], total, page, page_size)


@router.post(
    "/utility-bills",
    response_model=UtilityBillRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registra una bolletta",
)
def create_bill(payload: UtilityBillCreate, request: Request, db: DbSession, user: EditorUser):
    _get_property(db, payload.property_id, user, Permission.EDIT)
    bill = UtilityBill(**payload.model_dump())
    db.add(bill)
    db.flush()

    # La scadenza di pagamento compare subito nel pannello scadenze.
    deadline_service.sync_utility_bill(db, bill)
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="utility_bill",
        entity_id=bill.id,
        summary=f"Bolletta registrata: {bill.utility_type} {bill.amount} EUR",
        request=request,
    )
    db.commit()
    return bill


@router.get(
    "/utility-bills/{bill_id}", response_model=UtilityBillRead, summary="Dettaglio bolletta"
)
def read_bill(bill_id: int, db: DbSession, user: CurrentUser):
    bill = db.get(UtilityBill, bill_id)
    if bill is None:
        raise not_found("Bolletta")
    _get_property(db, bill.property_id, user)
    return bill


@router.patch(
    "/utility-bills/{bill_id}", response_model=UtilityBillRead, summary="Aggiorna una bolletta"
)
def update_bill(
    bill_id: int, payload: UtilityBillUpdate, request: Request, db: DbSession, user: EditorUser
):
    bill = db.get(UtilityBill, bill_id)
    if bill is None:
        raise not_found("Bolletta")
    _get_property(db, bill.property_id, user, Permission.EDIT)

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(bill, field, value)

    # Segnare la bolletta come pagata registra la data se non indicata.
    if changes.get("payment_status") == PaymentStatus.PAID and bill.paid_at is None:
        bill.paid_at = date.today()

    deadline_service.sync_utility_bill(db, bill)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="utility_bill",
        entity_id=bill.id,
        summary="Bolletta aggiornata",
        request=request,
    )
    db.commit()
    return bill


@router.delete("/utility-bills/{bill_id}", response_model=Message, summary="Elimina una bolletta")
def delete_bill(bill_id: int, request: Request, db: DbSession, user: DeleterUser):
    bill = db.get(UtilityBill, bill_id)
    if bill is None:
        raise not_found("Bolletta")
    _get_property(db, bill.property_id, user, Permission.DELETE)

    deadline_service.remove_for_source(db, DeadlineSource.UTILITY, bill.id)
    db.delete(bill)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="utility_bill",
        entity_id=bill_id,
        summary="Bolletta eliminata",
        request=request,
    )
    db.commit()
    return Message(detail="Bolletta eliminata.")


# ----------------------------------------------------------------- condominio
@router.get(
    "/properties/{property_id}/condo",
    response_model=list[CondoItemRead],
    summary="Voci condominiali",
)
def list_condo_items(
    property_id: int,
    db: DbSession,
    user: CurrentUser,
    item_type: str | None = None,
    fiscal_year: int | None = None,
):
    _get_property(db, property_id, user)
    stmt = select(CondoItem).where(CondoItem.property_id == property_id)
    if item_type:
        stmt = stmt.where(CondoItem.item_type == item_type)
    if fiscal_year:
        stmt = stmt.where(CondoItem.fiscal_year == fiscal_year)
    return db.scalars(
        stmt.order_by(CondoItem.due_date.desc().nullslast(), CondoItem.id.desc())
    ).all()


@router.post(
    "/condo-items",
    response_model=CondoItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea una voce condominiale",
)
def create_condo_item(payload: CondoItemCreate, request: Request, db: DbSession, user: EditorUser):
    _get_property(db, payload.property_id, user, Permission.EDIT)
    item = CondoItem(**payload.model_dump())
    db.add(item)
    db.flush()

    deadline_service.sync_condo_item(db, item)
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="condo_item",
        entity_id=item.id,
        summary=f"Voce condominiale creata: {item.title}",
        request=request,
    )
    db.commit()
    return item


@router.patch(
    "/condo-items/{item_id}", response_model=CondoItemRead, summary="Aggiorna una voce condominiale"
)
def update_condo_item(
    item_id: int, payload: CondoItemUpdate, request: Request, db: DbSession, user: EditorUser
):
    item = db.get(CondoItem, item_id)
    if item is None:
        raise not_found("Voce condominiale")
    _get_property(db, item.property_id, user, Permission.EDIT)

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(item, field, value)
    if changes.get("payment_status") == PaymentStatus.PAID and item.paid_at is None:
        item.paid_at = date.today()

    deadline_service.sync_condo_item(db, item)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="condo_item",
        entity_id=item.id,
        summary="Voce condominiale aggiornata",
        request=request,
    )
    db.commit()
    return item


@router.delete(
    "/condo-items/{item_id}", response_model=Message, summary="Elimina una voce condominiale"
)
def delete_condo_item(item_id: int, request: Request, db: DbSession, user: DeleterUser):
    item = db.get(CondoItem, item_id)
    if item is None:
        raise not_found("Voce condominiale")
    _get_property(db, item.property_id, user, Permission.DELETE)

    deadline_service.remove_for_source(db, DeadlineSource.CONDO, item.id)
    db.delete(item)
    audit.record(
        db,
        AuditAction.DELETE,
        user=user,
        entity_type="condo_item",
        entity_id=item_id,
        summary="Voce condominiale eliminata",
        request=request,
    )
    db.commit()
    return Message(detail="Voce condominiale eliminata.")
