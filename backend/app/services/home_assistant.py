"""Integrazione read-only con Home Assistant (Fase 2).

L'app non sostituisce Home Assistant: si limita a leggere gli stati delle
entita' agganciate ai dispositivi dell'inventario, tramite la REST API.
Il modulo e' completamente opzionale e disaccoppiato: se Home Assistant non
e' raggiungibile, l'inventario continua a funzionare senza errori.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.logging import get_logger
from app.models.property import DeviceAsset, SmartIntegration

logger = get_logger(__name__)

REQUEST_TIMEOUT = 10.0

# Attributi utili in una UI familiare: temperatura, consumo, batteria.
INTERESTING_ATTRIBUTES = (
    "friendly_name",
    "device_class",
    "unit_of_measurement",
    "battery_level",
    "current_temperature",
    "temperature",
    "humidity",
    "power",
    "current_power_w",
    "energy",
    "voltage",
)


class HomeAssistantError(RuntimeError):
    """Home Assistant non raggiungibile o non configurato."""


def _headers() -> dict[str, str]:
    if not settings.home_assistant_token:
        raise HomeAssistantError("HOME_ASSISTANT_TOKEN non configurato.")
    return {
        "Authorization": f"Bearer {settings.home_assistant_token}",
        "Content-Type": "application/json",
    }


def _base_url() -> str:
    if not settings.home_assistant_base_url:
        raise HomeAssistantError("HOME_ASSISTANT_BASE_URL non configurato.")
    return settings.home_assistant_base_url.rstrip("/")


def is_configured() -> bool:
    return bool(
        settings.home_assistant_enabled
        and settings.home_assistant_base_url
        and settings.home_assistant_token
    )


def check_status() -> dict[str, Any]:
    """Verifica la raggiungibilita' del gateway. Non solleva mai."""
    if not settings.home_assistant_enabled:
        return {"enabled": False, "reachable": False, "message": "Integrazione disattivata."}
    if not is_configured():
        return {
            "enabled": True,
            "reachable": False,
            "message": "URL o token di Home Assistant mancanti.",
        }
    try:
        response = httpx.get(f"{_base_url()}/api/", headers=_headers(), timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return {
            "enabled": True,
            "reachable": True,
            "message": response.json().get("message", "API in esecuzione."),
            "base_url": settings.home_assistant_base_url,
        }
    except (httpx.HTTPError, HomeAssistantError, ValueError) as exc:
        return {"enabled": True, "reachable": False, "message": f"Non raggiungibile: {exc}"}


def fetch_state(entity_id: str) -> dict[str, Any] | None:
    """Stato corrente di una entita'. `None` se assente o non raggiungibile."""
    if not is_configured():
        return None
    try:
        response = httpx.get(
            f"{_base_url()}/api/states/{entity_id}",
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, HomeAssistantError, ValueError) as exc:
        logger.warning(
            "stato Home Assistant non letto", extra={"entity": entity_id, "error": str(exc)}
        )
        return None


def list_entities() -> list[dict[str, Any]]:
    """Elenco delle entita' disponibili, per la scelta in fase di aggancio."""
    if not is_configured():
        return []
    try:
        response = httpx.get(
            f"{_base_url()}/api/states", headers=_headers(), timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        return [
            {
                "entity_id": item.get("entity_id"),
                "state": item.get("state"),
                "friendly_name": (item.get("attributes") or {}).get(
                    "friendly_name", item.get("entity_id")
                ),
                "domain": str(item.get("entity_id", "")).split(".")[0],
            }
            for item in response.json()
        ]
    except (httpx.HTTPError, HomeAssistantError, ValueError) as exc:
        logger.warning("elenco entita' non disponibile: %s", exc)
        return []


def _filter_attributes(attributes: dict[str, Any] | None) -> dict[str, Any]:
    if not attributes:
        return {}
    return {k: v for k, v in attributes.items() if k in INTERESTING_ATTRIBUTES}


def refresh_integrations(db: Session) -> int:
    """Aggiorna la cache degli stati per tutti i dispositivi agganciati."""
    if not is_configured():
        return 0
    integrations = list(
        db.scalars(
            select(SmartIntegration).where(
                SmartIntegration.provider == "home_assistant",
                SmartIntegration.entity_id.is_not(None),
            )
        ).all()
    )
    updated = 0
    for integration in integrations:
        state = fetch_state(integration.entity_id)
        if state is None:
            integration.last_state = "unavailable"
            continue
        integration.last_state = state.get("state")
        integration.last_attributes = _filter_attributes(state.get("attributes"))
        integration.last_seen_at = datetime.now(UTC)
        updated += 1
    db.commit()
    logger.info("stati smart aggiornati", extra={"updated": updated, "total": len(integrations)})
    return updated


def smart_devices_overview(db: Session, property_ids: list[int] | None = None) -> list[dict]:
    """Vista semplificata per la UI familiare: nome, stanza, stato, metriche."""
    stmt = (
        select(DeviceAsset)
        .options(selectinload(DeviceAsset.integration))
        .join(SmartIntegration, SmartIntegration.device_id == DeviceAsset.id)
        .where(DeviceAsset.is_disposed.is_(False))
        .order_by(DeviceAsset.room, DeviceAsset.name)
    )
    if property_ids is not None:
        stmt = stmt.where(DeviceAsset.property_id.in_(property_ids))

    overview: list[dict] = []
    for device in db.scalars(stmt).all():
        integration = device.integration
        attributes = (integration.last_attributes or {}) if integration else {}
        overview.append(
            {
                "device_id": device.id,
                "name": device.name,
                "room": device.room,
                "property_id": device.property_id,
                "category": device.category,
                "provider": integration.provider if integration else None,
                "entity_id": integration.entity_id if integration else None,
                "state": integration.last_state if integration else None,
                "online": bool(
                    integration and integration.last_state not in (None, "unavailable", "unknown")
                ),
                "last_seen_at": integration.last_seen_at if integration else None,
                "metrics": {
                    "temperature": attributes.get("current_temperature")
                    or attributes.get("temperature"),
                    "humidity": attributes.get("humidity"),
                    "battery": attributes.get("battery_level"),
                    "power": attributes.get("power") or attributes.get("current_power_w"),
                    "unit": attributes.get("unit_of_measurement"),
                },
            }
        )
    return overview
