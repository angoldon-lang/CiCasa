"""Integrazione Smart Home: stato Home Assistant e vista dispositivi."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models.enums import Permission
from app.schemas.common import OperationResult
from app.services import home_assistant
from app.services.permissions import accessible_scope_ids

router = APIRouter(tags=["Smart Home"])


@router.get(
    "/integrations/home-assistant/status",
    response_model=dict,
    summary="Stato del gateway Home Assistant",
)
def home_assistant_status(user: CurrentUser):
    """Diagnostica non bloccante: se il gateway manca, il modulo resta inerte."""
    return home_assistant.check_status()


@router.get(
    "/integrations/home-assistant/entities",
    response_model=list[dict],
    summary="Entita' disponibili su Home Assistant",
)
def home_assistant_entities(admin: AdminUser, domain: str | None = None):
    entities = home_assistant.list_entities()
    if domain:
        entities = [e for e in entities if e["domain"] == domain]
    return entities


@router.post(
    "/integrations/home-assistant/refresh",
    response_model=OperationResult,
    summary="Aggiorna gli stati dei dispositivi collegati",
)
def refresh_states(db: DbSession, admin: AdminUser):
    if not home_assistant.is_configured():
        return OperationResult(
            success=False,
            detail="Home Assistant non configurato: impostare URL e token nel file .env.",
        )
    updated = home_assistant.refresh_integrations(db)
    return OperationResult(detail=f"Stati aggiornati per {updated} dispositivi.", affected=updated)


@router.get("/smart/devices", response_model=list[dict], summary="Dispositivi smart di casa")
def smart_devices(db: DbSession, user: CurrentUser, property_id: int | None = None):
    """Vista familiare semplificata: stanza, stato online, metriche essenziali."""
    allowed = accessible_scope_ids(db, user, "property", Permission.READ)
    if property_id is not None:
        allowed = [property_id] if allowed is None else [p for p in allowed if p == property_id]
    return home_assistant.smart_devices_overview(db, allowed)
