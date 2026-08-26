"""Inventario dispositivi, garanzie, manutenzioni e aggancio smart home."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import (
    CurrentUser,
    DbSession,
    DeleterUser,
    EditorUser,
    forbidden,
    not_found,
)
from app.models.document import Document
from app.models.enums import (
    AuditAction,
    DeadlineSource,
    DeviceCategory,
    MaintenanceStatus,
    Permission,
)
from app.models.property import (
    DeviceAsset,
    DeviceDocument,
    MaintenanceRecord,
    Property,
    SmartIntegration,
)
from app.schemas.common import Message, Page
from app.schemas.property import (
    DeviceCreate,
    DeviceDetail,
    DeviceDocumentLink,
    DeviceDocumentRead,
    DeviceRead,
    DeviceUpdate,
    MaintenanceCreate,
    MaintenanceRead,
    MaintenanceUpdate,
    SmartIntegrationRead,
    SmartIntegrationWrite,
)
from app.services import audit
from app.services import deadlines as deadline_service
from app.services.permissions import accessible_scope_ids, has_scope_access

router = APIRouter(tags=["Inventario"])


def _check_property(db: DbSession, property_id: int, user, permission=Permission.READ) -> None:
    if db.get(Property, property_id) is None:
        raise not_found("Abitazione")
    if not has_scope_access(db, user, "property", property_id, permission):
        raise forbidden("Non hai accesso a questa abitazione.")


def _get_device(db: DbSession, device_id: int, user, permission=Permission.READ) -> DeviceAsset:
    device = db.get(DeviceAsset, device_id)
    if device is None:
        raise not_found("Dispositivo")
    _check_property(db, device.property_id, user, permission)
    return device


def _compute_warranty_expiry(
    purchase_date: date | None, warranty_months: int | None, explicit: date | None
) -> date | None:
    """La data esplicita vince; altrimenti si calcola da acquisto + durata."""
    if explicit is not None:
        return explicit
    if purchase_date and warranty_months:
        # Aggiunta di mesi senza dipendenze esterne, gestendo il fine mese.
        month_index = purchase_date.month - 1 + warranty_months
        year = purchase_date.year + month_index // 12
        month = month_index % 12 + 1
        day = min(
            purchase_date.day,
            [
                31,
                29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                31,
                30,
                31,
                30,
                31,
                31,
                30,
                31,
                30,
                31,
            ][month - 1],
        )
        return date(year, month, day)
    return None


@router.get("/devices", response_model=Page[DeviceRead], summary="Elenco dispositivi")
def list_devices(
    db: DbSession,
    user: CurrentUser,
    property_id: int | None = None,
    room: str | None = None,
    category: DeviceCategory | None = None,
    q: str | None = None,
    warranty_expiring_days: int | None = Query(default=None, ge=0, le=3650),
    include_disposed: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    stmt = select(DeviceAsset)
    allowed = accessible_scope_ids(db, user, "property", Permission.READ)
    if allowed is not None:
        stmt = stmt.where(DeviceAsset.property_id.in_(allowed))
    if property_id is not None:
        _check_property(db, property_id, user)
        stmt = stmt.where(DeviceAsset.property_id == property_id)
    if room:
        stmt = stmt.where(DeviceAsset.room.ilike(f"%{room}%"))
    if category is not None:
        stmt = stmt.where(DeviceAsset.category == category)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            DeviceAsset.name.ilike(pattern)
            | DeviceAsset.brand.ilike(pattern)
            | DeviceAsset.model.ilike(pattern)
            | DeviceAsset.serial_number.ilike(pattern)
        )
    if warranty_expiring_days is not None:
        horizon = date.today() + timedelta(days=warranty_expiring_days)
        stmt = stmt.where(
            DeviceAsset.warranty_expires_at.is_not(None),
            DeviceAsset.warranty_expires_at <= horizon,
            DeviceAsset.warranty_expires_at >= date.today(),
        )
    if not include_disposed:
        stmt = stmt.where(DeviceAsset.is_disposed.is_(False))

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(DeviceAsset.room.nullslast(), DeviceAsset.name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page.build([DeviceRead.model_validate(r) for r in rows], total, page, page_size)


@router.post(
    "/devices",
    response_model=DeviceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Aggiunge un dispositivo",
)
def create_device(payload: DeviceCreate, request: Request, db: DbSession, user: EditorUser):
    _check_property(db, payload.property_id, user, Permission.EDIT)

    device = DeviceAsset(**payload.model_dump())
    device.warranty_expires_at = _compute_warranty_expiry(
        device.purchase_date, device.warranty_months, payload.warranty_expires_at
    )
    db.add(device)
    db.flush()

    # La garanzia diventa immediatamente una scadenza monitorata.
    deadline_service.sync_device(db, device)
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="device",
        entity_id=device.id,
        summary=f"Dispositivo aggiunto: {device.name}",
        request=request,
    )
    db.commit()
    return device


@router.get("/devices/{device_id}", response_model=DeviceDetail, summary="Dettaglio dispositivo")
def read_device(device_id: int, db: DbSession, user: CurrentUser):
    device = db.scalar(
        select(DeviceAsset)
        .options(
            selectinload(DeviceAsset.documents).selectinload(DeviceDocument.document),
            selectinload(DeviceAsset.maintenances),
            selectinload(DeviceAsset.integration),
        )
        .where(DeviceAsset.id == device_id)
    )
    if device is None:
        raise not_found("Dispositivo")
    _check_property(db, device.property_id, user)

    detail = DeviceDetail.model_validate(device)
    detail.documents = [
        DeviceDocumentRead(
            id=link.id,
            document_id=link.document_id,
            role=link.role,
            title=link.document.title if link.document else None,
        )
        for link in device.documents
    ]
    detail.maintenances = [MaintenanceRead.model_validate(m) for m in device.maintenances]
    detail.integration = (
        SmartIntegrationRead.model_validate(device.integration) if device.integration else None
    )
    if device.warranty_expires_at:
        detail.warranty_days_left = (device.warranty_expires_at - date.today()).days
    return detail


@router.patch("/devices/{device_id}", response_model=DeviceRead, summary="Aggiorna un dispositivo")
def update_device(
    device_id: int, payload: DeviceUpdate, request: Request, db: DbSession, user: EditorUser
):
    device = _get_device(db, device_id, user, Permission.EDIT)
    changes = payload.model_dump(exclude_unset=True)

    if "property_id" in changes and changes["property_id"] != device.property_id:
        _check_property(db, changes["property_id"], user, Permission.EDIT)

    for field, value in changes.items():
        setattr(device, field, value)

    # Ricalcolo della scadenza garanzia quando cambiano acquisto o durata,
    # a meno che sia stata indicata esplicitamente in questa stessa richiesta.
    if "warranty_expires_at" not in changes and (
        "purchase_date" in changes or "warranty_months" in changes
    ):
        device.warranty_expires_at = _compute_warranty_expiry(
            device.purchase_date, device.warranty_months, None
        )

    deadline_service.sync_device(db, device)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="device",
        entity_id=device.id,
        summary=f"Dispositivo aggiornato: {device.name}",
        request=request,
    )
    db.commit()
    return device


@router.delete(
    "/devices/{device_id}", response_model=Message, summary="Elimina o dismette un dispositivo"
)
def delete_device(
    device_id: int, request: Request, db: DbSession, user: DeleterUser, hard: bool = False
):
    device = _get_device(db, device_id, user, Permission.DELETE)
    name = device.name

    if hard:
        deadline_service.remove_for_source(db, DeadlineSource.DEVICE, device.id)
        for record in device.maintenances:
            deadline_service.remove_for_source(db, DeadlineSource.MAINTENANCE, record.id)
        db.delete(device)
        audit.record(
            db,
            AuditAction.DELETE,
            user=user,
            entity_type="device",
            entity_id=device_id,
            summary=f"Dispositivo eliminato: {name}",
            request=request,
        )
        db.commit()
        return Message(detail="Dispositivo eliminato.")

    # Dismissione: si conserva lo storico ma spariscono le scadenze attive.
    device.is_disposed = True
    deadline_service.sync_device(db, device)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="device",
        entity_id=device.id,
        summary=f"Dispositivo dismesso: {name}",
        request=request,
    )
    db.commit()
    return Message(detail="Dispositivo segnato come dismesso.")


# ------------------------------------------------------------------ allegati
@router.post(
    "/devices/{device_id}/documents",
    response_model=DeviceDocumentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Collega un documento al dispositivo",
)
def link_document(
    device_id: int,
    payload: DeviceDocumentLink,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    device = _get_device(db, device_id, user, Permission.EDIT)
    document = db.get(Document, payload.document_id)
    if document is None:
        raise not_found("Documento")

    existing = db.scalar(
        select(DeviceDocument).where(
            DeviceDocument.device_id == device.id,
            DeviceDocument.document_id == payload.document_id,
        )
    )
    if existing is not None:
        existing.role = payload.role
        db.commit()
        return DeviceDocumentRead(
            id=existing.id,
            document_id=existing.document_id,
            role=existing.role,
            title=document.title,
        )

    link = DeviceDocument(device_id=device.id, document_id=payload.document_id, role=payload.role)
    db.add(link)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="device",
        entity_id=device.id,
        summary=f"Documento collegato ({payload.role})",
        request=request,
    )
    db.commit()
    return DeviceDocumentRead(
        id=link.id, document_id=link.document_id, role=link.role, title=document.title
    )


@router.delete(
    "/devices/{device_id}/documents/{link_id}",
    response_model=Message,
    summary="Scollega un documento",
)
def unlink_document(device_id: int, link_id: int, db: DbSession, user: EditorUser):
    _get_device(db, device_id, user, Permission.EDIT)
    link = db.get(DeviceDocument, link_id)
    if link is None or link.device_id != device_id:
        raise not_found("Collegamento")
    db.delete(link)
    db.commit()
    return Message(detail="Documento scollegato.")


# -------------------------------------------------------------- manutenzioni
@router.get(
    "/devices/{device_id}/maintenances",
    response_model=list[MaintenanceRead],
    summary="Manutenzioni del dispositivo",
)
def list_maintenances(device_id: int, db: DbSession, user: CurrentUser):
    _get_device(db, device_id, user)
    return db.scalars(
        select(MaintenanceRecord)
        .where(MaintenanceRecord.device_id == device_id)
        .order_by(MaintenanceRecord.scheduled_for.desc().nullslast())
    ).all()


@router.post(
    "/devices/{device_id}/maintenances",
    response_model=MaintenanceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Programma una manutenzione",
)
def create_maintenance(
    device_id: int,
    payload: MaintenanceCreate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    device = _get_device(db, device_id, user, Permission.EDIT)
    record = MaintenanceRecord(device_id=device.id, **payload.model_dump())
    db.add(record)
    db.flush()

    deadline_service.sync_maintenance(db, record, device.property_id)
    audit.record(
        db,
        AuditAction.CREATE,
        user=user,
        entity_type="maintenance",
        entity_id=record.id,
        summary=f"Manutenzione programmata: {record.title}",
        request=request,
    )
    db.commit()
    return record


@router.patch(
    "/maintenances/{maintenance_id}",
    response_model=MaintenanceRead,
    summary="Aggiorna una manutenzione",
)
def update_maintenance(
    maintenance_id: int,
    payload: MaintenanceUpdate,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    record = db.get(MaintenanceRecord, maintenance_id)
    if record is None:
        raise not_found("Manutenzione")
    device = _get_device(db, record.device_id, user, Permission.EDIT)

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(record, field, value)

    # Completare un intervento ricorrente pianifica automaticamente il prossimo.
    completed_now = changes.get("status") == MaintenanceStatus.DONE or "performed_at" in changes
    if completed_now and record.recurrence_months and record.performed_at:
        months = record.recurrence_months
        month_index = record.performed_at.month - 1 + months
        year = record.performed_at.year + month_index // 12
        month = month_index % 12 + 1
        day = min(record.performed_at.day, 28)
        next_record = MaintenanceRecord(
            device_id=record.device_id,
            title=record.title,
            scheduled_for=date(year, month, day),
            status=MaintenanceStatus.PLANNED,
            technician=record.technician,
            recurrence_months=months,
        )
        db.add(next_record)
        db.flush()
        deadline_service.sync_maintenance(db, next_record, device.property_id)

    deadline_service.sync_maintenance(db, record, device.property_id)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="maintenance",
        entity_id=record.id,
        summary="Manutenzione aggiornata",
        request=request,
    )
    db.commit()
    return record


@router.delete(
    "/maintenances/{maintenance_id}", response_model=Message, summary="Elimina una manutenzione"
)
def delete_maintenance(maintenance_id: int, db: DbSession, user: DeleterUser):
    record = db.get(MaintenanceRecord, maintenance_id)
    if record is None:
        raise not_found("Manutenzione")
    _get_device(db, record.device_id, user, Permission.DELETE)

    deadline_service.remove_for_source(db, DeadlineSource.MAINTENANCE, record.id)
    db.delete(record)
    db.commit()
    return Message(detail="Manutenzione eliminata.")


# ------------------------------------------------------------- integrazione smart
@router.put(
    "/devices/{device_id}/integration",
    response_model=SmartIntegrationRead,
    summary="Collega il dispositivo a Home Assistant o MQTT",
)
def set_integration(
    device_id: int,
    payload: SmartIntegrationWrite,
    request: Request,
    db: DbSession,
    user: EditorUser,
):
    device = _get_device(db, device_id, user, Permission.EDIT)
    integration = device.integration
    if integration is None:
        integration = SmartIntegration(device_id=device.id)
        db.add(integration)

    for field, value in payload.model_dump().items():
        setattr(integration, field, value)
    device.is_smart = True

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="device",
        entity_id=device.id,
        summary=f"Integrazione smart configurata ({payload.provider})",
        request=request,
    )
    db.commit()
    return integration


@router.delete(
    "/devices/{device_id}/integration",
    response_model=Message,
    summary="Rimuove l'integrazione smart",
)
def delete_integration(device_id: int, db: DbSession, user: EditorUser):
    device = _get_device(db, device_id, user, Permission.EDIT)
    if device.integration is None:
        raise not_found("Integrazione")
    db.delete(device.integration)
    device.is_smart = False
    db.commit()
    return Message(detail="Integrazione rimossa.")
