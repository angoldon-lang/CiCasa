"""Invio notifiche multicanale: in-app, email SMTP, Telegram.

Le notifiche in-app sono sempre attive: sono il canale di riferimento e non
dipendono da servizi esterni.  Email e Telegram restano i fallback affidabili
quando le Web Push non sono disponibili (tipicamente su iOS).
"""

from __future__ import annotations

import smtplib
from datetime import UTC, date, datetime
from email.message import EmailMessage

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.deadline import (
    DEFAULT_REMINDER_OFFSETS,
    Deadline,
    Notification,
    NotificationPreference,
)
from app.models.enums import (
    DeadlineSeverity,
    DeadlineStatus,
    NotificationChannel,
    NotificationStatus,
)
from app.models.user import User

logger = get_logger(__name__)

_SEVERITY_PREFIX = {
    DeadlineSeverity.URGENT: "🔴",
    DeadlineSeverity.WARNING: "🟠",
    DeadlineSeverity.INFO: "🔵",
}


class NotificationError(RuntimeError):
    """Invio non riuscito su un canale esterno."""


# ------------------------------------------------------------------ preferenze
def get_or_create_preference(db: Session, user: User) -> NotificationPreference:
    preference = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user.id)
    )
    if preference is None:
        preference = NotificationPreference(
            user_id=user.id,
            email_address=user.email,
            default_reminder_offsets=list(DEFAULT_REMINDER_OFFSETS),
        )
        db.add(preference)
        db.flush()
    return preference


# --------------------------------------------------------------------- canali
def send_email(to_address: str, subject: str, body: str) -> None:
    if not settings.smtp_enabled:
        raise NotificationError("Canale email non abilitato (SMTP_ENABLED=false).")
    if not settings.smtp_host:
        raise NotificationError("SMTP_HOST non configurato.")

    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise NotificationError(f"Invio email non riuscito: {exc}") from exc


def send_telegram(chat_id: str, text: str) -> None:
    if not settings.telegram_enabled:
        raise NotificationError("Canale Telegram non abilitato (TELEGRAM_ENABLED=false).")
    if not settings.telegram_bot_token:
        raise NotificationError("TELEGRAM_BOT_TOKEN non configurato.")

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        response = httpx.post(
            url,
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
            timeout=20.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise NotificationError(f"Invio Telegram non riuscito: {exc}") from exc


def dispatch(db: Session, notification: Notification) -> bool:
    """Recapita una notifica sul canale indicato e ne aggiorna lo stato."""
    notification.attempts += 1
    try:
        if notification.channel == NotificationChannel.IN_APP:
            pass  # la notifica in-app esiste gia': la riga stessa e' il recapito
        elif notification.channel == NotificationChannel.EMAIL:
            preference = db.scalar(
                select(NotificationPreference).where(
                    NotificationPreference.user_id == notification.user_id
                )
            )
            address = (preference.email_address if preference else None) or (
                notification.user.email if notification.user else None
            )
            if not address:
                raise NotificationError("Nessun indirizzo email configurato per l'utente.")
            send_email(address, notification.title, notification.body)
        elif notification.channel == NotificationChannel.TELEGRAM:
            preference = db.scalar(
                select(NotificationPreference).where(
                    NotificationPreference.user_id == notification.user_id
                )
            )
            chat_id = (
                preference.telegram_chat_id if preference else None
            ) or settings.telegram_default_chat_id
            if not chat_id:
                raise NotificationError("Nessuna chat Telegram configurata.")
            send_telegram(chat_id, f"<b>{notification.title}</b>\n{notification.body}")
        elif notification.channel == NotificationChannel.WEB_PUSH:
            # Le Web Push richiedono chiavi VAPID e una PWA installata:
            # previste in Fase 3, per ora l'invio non e' disponibile.
            raise NotificationError("Canale Web Push non ancora disponibile.")

        notification.status = NotificationStatus.SENT
        notification.sent_at = datetime.now(UTC)
        notification.last_error = None
        return True

    except NotificationError as exc:
        notification.status = NotificationStatus.FAILED
        notification.last_error = str(exc)[:1000]
        logger.warning(
            "notifica non recapitata",
            extra={"channel": notification.channel, "error": str(exc)},
        )
        return False


# ----------------------------------------------------------------- generazione
def _message_for(deadline: Deadline, today: date) -> tuple[str, str]:
    left = (deadline.due_date - today).days
    if left < 0:
        when = f"scaduta da {abs(left)} giorn{'o' if abs(left) == 1 else 'i'}"
    elif left == 0:
        when = "scade oggi"
    elif left == 1:
        when = "scade domani"
    else:
        when = f"scade fra {left} giorni"

    severity = deadline.computed_severity(today)
    title = f"{_SEVERITY_PREFIX.get(severity, '🔵')} {deadline.title} — {when}"

    body_lines = [
        f"Scadenza: {deadline.due_date.strftime('%d/%m/%Y')} ({when}).",
    ]
    if deadline.amount is not None:
        body_lines.append(f"Importo: {deadline.amount} EUR.")
    if deadline.description:
        body_lines.append(deadline.description)
    body_lines.append(f"Apri in CiCasa: {settings.app_base_url}/scadenze/{deadline.id}")
    return title, "\n".join(body_lines)


def create_reminders(
    db: Session, deadline: Deadline, today: date | None = None
) -> list[Notification]:
    """Crea le notifiche dovute oggi per una scadenza, senza duplicarle.

    Il vincolo di unicita' `(deadline, user, channel, offset)` garantisce che
    una riesecuzione dello scheduler nello stesso giorno non generi doppioni.
    """
    today = today or date.today()
    if deadline.status != DeadlineStatus.OPEN:
        return []

    days_left = (deadline.due_date - today).days
    offsets = sorted(deadline.reminder_offsets or DEFAULT_REMINDER_OFFSETS, reverse=True)

    # Una scadenza superata genera un unico promemoria di sollecito (offset -1).
    if days_left < 0:
        applicable = -1
    elif days_left in offsets:
        applicable = days_left
    else:
        return []

    recipients = _recipients_for(db, deadline)
    created: list[Notification] = []

    for user in recipients:
        preference = get_or_create_preference(db, user)
        channels = [NotificationChannel.IN_APP] if preference.in_app_enabled else []
        if preference.email_enabled:
            channels.append(NotificationChannel.EMAIL)
        if preference.telegram_enabled:
            channels.append(NotificationChannel.TELEGRAM)

        title, body = _message_for(deadline, today)
        for channel in channels:
            already = db.scalar(
                select(Notification).where(
                    Notification.deadline_id == deadline.id,
                    Notification.user_id == user.id,
                    Notification.channel == channel,
                    Notification.offset_days == applicable,
                )
            )
            if already is not None:
                continue
            notification = Notification(
                user_id=user.id,
                deadline_id=deadline.id,
                channel=channel,
                offset_days=applicable,
                title=title,
                body=body,
                severity=deadline.computed_severity(today),
                link=f"/scadenze/{deadline.id}",
                status=NotificationStatus.PENDING,
            )
            db.add(notification)
            db.flush()
            created.append(notification)
    return created


def _recipients_for(db: Session, deadline: Deadline) -> list[User]:
    """Destinatari: l'assegnatario se presente, altrimenti tutti gli adulti."""
    if deadline.assignee_id:
        user = db.get(User, deadline.assignee_id)
        if user and user.is_active:
            return [user]
    return list(
        db.scalars(
            select(User).where(
                User.is_active.is_(True),
                User.role.in_(["admin", "adult"]),
            )
        ).all()
    )


def notify_user(
    db: Session,
    user: User,
    title: str,
    body: str,
    severity: str = DeadlineSeverity.INFO,
    link: str | None = None,
    channels: list[str] | None = None,
) -> list[Notification]:
    """Notifica di sistema non legata a una scadenza (backup, export, integrita')."""
    preference = get_or_create_preference(db, user)
    if channels is None:
        channels = [NotificationChannel.IN_APP]
        if preference.email_enabled:
            channels.append(NotificationChannel.EMAIL)
        if preference.telegram_enabled:
            channels.append(NotificationChannel.TELEGRAM)

    created: list[Notification] = []
    for channel in channels:
        notification = Notification(
            user_id=user.id,
            channel=channel,
            title=title,
            body=body,
            severity=severity,
            link=link,
            status=NotificationStatus.PENDING,
        )
        db.add(notification)
        db.flush()
        dispatch(db, notification)
        created.append(notification)
    db.flush()
    return created


def unread_count(db: Session, user: User) -> int:
    """Numero di notifiche in-app non ancora lette (badge del centro notifiche)."""
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.channel == NotificationChannel.IN_APP,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )
