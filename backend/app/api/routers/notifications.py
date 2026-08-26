"""Centro notifiche in-app e preferenze di recapito."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, bad_request, not_found
from app.models.deadline import Notification
from app.models.enums import (
    AuditAction,
    DeadlineSeverity,
    NotificationChannel,
    NotificationStatus,
)
from app.schemas.common import Message, OperationResult, Page
from app.schemas.deadline import (
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
    NotificationRead,
    NotificationTestRequest,
)
from app.services import audit
from app.services import notifications as notification_service

router = APIRouter(prefix="/notifications", tags=["Notifiche"])


@router.get("", response_model=Page[NotificationRead], summary="Centro notifiche")
def list_notifications(
    db: DbSession,
    user: CurrentUser,
    unread_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
):
    stmt = select(Notification).where(
        Notification.user_id == user.id,
        Notification.channel == NotificationChannel.IN_APP,
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page.build([NotificationRead.model_validate(r) for r in rows], total, page, page_size)


@router.get("/unread-count", response_model=dict, summary="Numero di notifiche non lette")
def unread_count(db: DbSession, user: CurrentUser):
    return {"unread": notification_service.unread_count(db, user)}


@router.post("/{notification_id}/read", response_model=Message, summary="Segna come letta")
def mark_read(notification_id: int, db: DbSession, user: CurrentUser):
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise not_found("Notifica")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        notification.status = NotificationStatus.READ
        db.commit()
    return Message(detail="Notifica segnata come letta.")


@router.post("/read-all", response_model=OperationResult, summary="Segna tutte come lette")
def mark_all_read(db: DbSession, user: CurrentUser):
    now = datetime.now(UTC)
    rows = db.scalars(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.channel == NotificationChannel.IN_APP,
            Notification.read_at.is_(None),
        )
    ).all()
    for notification in rows:
        notification.read_at = now
        notification.status = NotificationStatus.READ
    db.commit()
    return OperationResult(detail="Notifiche segnate come lette.", affected=len(rows))


@router.get(
    "/preferences",
    response_model=NotificationPreferenceRead,
    summary="Preferenze di notifica",
)
def read_preferences(db: DbSession, user: CurrentUser):
    preference = notification_service.get_or_create_preference(db, user)
    db.commit()
    return preference


@router.patch(
    "/preferences",
    response_model=NotificationPreferenceRead,
    summary="Aggiorna le preferenze di notifica",
)
def update_preferences(
    payload: NotificationPreferenceUpdate, request: Request, db: DbSession, user: CurrentUser
):
    preference = notification_service.get_or_create_preference(db, user)
    changes = payload.model_dump(exclude_unset=True)

    # Un canale si attiva solo se il server e' configurato per usarlo:
    # altrimenti l'utente crederebbe di ricevere avvisi che non partiranno mai.
    from app.core.config import settings

    if changes.get("email_enabled") and not settings.smtp_enabled:
        raise bad_request("Il canale email non e' configurato sul server (SMTP_ENABLED=false).")
    if changes.get("telegram_enabled") and not settings.telegram_enabled:
        raise bad_request(
            "Il canale Telegram non e' configurato sul server (TELEGRAM_ENABLED=false)."
        )

    for field, value in changes.items():
        setattr(preference, field, value)

    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="notification_preference",
        entity_id=preference.id,
        summary="Preferenze di notifica aggiornate",
        request=request,
    )
    db.commit()
    return preference


@router.post("/test", response_model=OperationResult, summary="Invia una notifica di prova")
def send_test(payload: NotificationTestRequest, request: Request, db: DbSession, user: CurrentUser):
    """Verifica end-to-end di un canale prima di affidargli le scadenze reali."""
    created = notification_service.notify_user(
        db,
        user,
        title="Notifica di prova da CiCasa",
        body=(
            "Se stai leggendo questo messaggio il canale funziona correttamente. "
            "Le scadenze verranno recapitate allo stesso modo."
        ),
        severity=DeadlineSeverity.INFO,
        link="/impostazioni/notifiche",
        channels=[payload.channel],
    )
    audit.record(
        db,
        AuditAction.NOTIFY,
        user=user,
        summary=f"Notifica di prova su {payload.channel}",
        request=request,
    )
    db.commit()

    failed = [n for n in created if n.status == NotificationStatus.FAILED]
    if failed:
        return OperationResult(
            success=False,
            detail=f"Invio non riuscito: {failed[0].last_error}",
            affected=0,
        )
    return OperationResult(detail="Notifica di prova inviata.", affected=len(created))
