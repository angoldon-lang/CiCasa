"""Scrittura del registro di audit.

Il registro non deve mai contenere il contenuto dei documenti: si registrano
solo azione, entita' coinvolta, esito e metadati non sensibili.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.audit import AuditLog
from app.models.enums import AuditAction
from app.models.user import User

logger = get_logger(__name__)

# Chiavi che non devono mai finire nei dettagli di audit.
_FORBIDDEN_DETAIL_KEYS = {
    "password",
    "pin",
    "token",
    "secret",
    "content",
    "ocr_text",
    "tax_code",
    "hashed_password",
    "wrapped_key",
    "nonce",
    "totp_secret",
    "recovery_code",
}


def _sanitize(details: dict[str, Any] | None) -> dict[str, Any] | None:
    if not details:
        return None
    clean: dict[str, Any] = {}
    for key, value in details.items():
        if any(forbidden in key.lower() for forbidden in _FORBIDDEN_DETAIL_KEYS):
            clean[key] = "[omesso]"
        elif isinstance(value, str) and len(value) > 200:
            clean[key] = value[:200] + "…"
        else:
            clean[key] = value
    return clean


def record(
    db: Session,
    action: AuditAction | str,
    *,
    user: User | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    summary: str | None = None,
    success: bool = True,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
    commit: bool = False,
) -> AuditLog:
    """Registra un evento. Non solleva mai: l'audit non deve bloccare l'operazione."""
    entry = AuditLog(
        created_at=datetime.now(UTC),
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        action=str(action),
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary[:255] if summary else None,
        success=success,
        details=_sanitize(details),
    )
    if request is not None:
        client = request.client
        forwarded = request.headers.get("x-forwarded-for", "")
        entry.ip_address = forwarded.split(",")[0].strip() or (client.host if client else None)
        entry.user_agent = (request.headers.get("user-agent") or "")[:255] or None

    try:
        db.add(entry)
        db.flush()
        if commit:
            db.commit()
    except Exception as exc:  # pragma: no cover - l'audit non deve mai bloccare
        logger.error("scrittura audit non riuscita: %s", exc)
        db.rollback()
    return entry


def purge_old_entries(db: Session, retention_days: int) -> int:
    """Elimina le voci piu' vecchie della retention configurata."""
    if retention_days <= 0:
        return 0
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    result = db.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
    db.commit()
    return int(result.rowcount or 0)


def recent(db: Session, limit: int = 50, entity_type: str | None = None) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    return list(db.scalars(stmt).all())
