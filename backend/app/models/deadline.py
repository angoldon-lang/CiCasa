"""Scadenziario centralizzato e notifiche."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IdMixin, TimestampMixin
from app.models.enums import (
    DeadlineSeverity,
    DeadlineSource,
    DeadlineStatus,
    NotificationChannel,
    NotificationStatus,
    RecurrenceRule,
)

if TYPE_CHECKING:
    from app.models.property import Property
    from app.models.user import FamilyMember, User

# Offset di reminder previsti dal PRD (giorni prima della scadenza).
DEFAULT_REMINDER_OFFSETS: list[int] = [30, 7, 1]
ALLOWED_REMINDER_OFFSETS: tuple[int, ...] = (90, 60, 30, 15, 7, 1, 0)


class Deadline(IdMixin, TimestampMixin, Base):
    """Scadenza, creata manualmente o generata da un altro modulo.

    Le scadenze automatiche portano `source_type`/`source_id` valorizzati e
    `auto_generated=True`: vengono risincronizzate quando l'entita' di origine
    cambia, e rimosse se l'origine sparisce.
    """

    __tablename__ = "deadlines"
    __table_args__ = (
        Index("ix_deadline_due_status", "due_date", "status"),
        UniqueConstraint("source_type", "source_id", "source_key", name="uq_deadline_source"),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DeadlineStatus.OPEN, index=True
    )
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default=DeadlineSeverity.INFO)

    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DeadlineSource.MANUAL, index=True
    )
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Discriminante quando una stessa entita' genera piu' scadenze
    # (es. garanzia standard ed estensione di garanzia sullo stesso device).
    source_key: Mapped[str] = mapped_column(String(40), nullable=False, default="main")
    auto_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    property_id: Mapped[int | None] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=True, index=True
    )
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("family_members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    recurrence: Mapped[str] = mapped_column(String(20), nullable=False, default=RecurrenceRule.NONE)
    recurrence_interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recurrence_until: Mapped[date | None] = mapped_column(Date, nullable=True)

    reminder_offsets: Mapped[list] = mapped_column(
        JSON, nullable=False, default=lambda: list(DEFAULT_REMINDER_OFFSETS)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    postponed_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    member: Mapped[FamilyMember | None] = relationship()
    assignee: Mapped[User | None] = relationship()
    property: Mapped[Property | None] = relationship()
    notifications: Mapped[list[Notification]] = relationship(
        back_populates="deadline", cascade="all, delete-orphan"
    )

    # ------------------------------------------------------------------ helpers
    def days_until_due(self, today: date | None = None) -> int:
        """Giorni mancanti alla scadenza (negativi se gia' superata).

        Il nome differisce dal campo `days_left` dello schema API di proposito:
        Pydantic, leggendo dagli attributi ORM, prenderebbe altrimenti il
        metodo al posto del valore calcolato.
        """
        return (self.due_date - (today or date.today())).days

    def computed_severity(self, today: date | None = None) -> str:
        """Severita' effettiva, alzata automaticamente all'avvicinarsi della data."""
        if self.status != DeadlineStatus.OPEN:
            return self.severity
        left = self.days_until_due(today)
        if left < 0:
            return DeadlineSeverity.URGENT
        if left <= 7:
            return DeadlineSeverity.URGENT
        if left <= 30:
            return DeadlineSeverity.WARNING
        return self.severity


class NotificationPreference(IdMixin, TimestampMixin, Base):
    """Canali attivi e configurazione per singolo utente."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    web_push_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    email_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    web_push_subscription: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Offset di reminder predefiniti per le nuove scadenze dell'utente.
    default_reminder_offsets: Mapped[list] = mapped_column(
        JSON, nullable=False, default=lambda: list(DEFAULT_REMINDER_OFFSETS)
    )
    # Finestra di silenzio (HH:MM); le notifiche vengono posticipate.
    quiet_hours_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    quiet_hours_end: Mapped[str | None] = mapped_column(String(5), nullable=True)

    user: Mapped[User] = relationship(back_populates="notification_preference")


class Notification(IdMixin, TimestampMixin, Base):
    """Singolo invio di notifica su un canale, con esito e tentativi."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notification_user_status", "user_id", "status"),
        UniqueConstraint(
            "deadline_id",
            "user_id",
            "channel",
            "offset_days",
            name="uq_notification_dedup",
        ),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    deadline_id: Mapped[int | None] = mapped_column(
        ForeignKey("deadlines.id", ondelete="CASCADE"), nullable=True, index=True
    )

    channel: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationChannel.IN_APP
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=NotificationStatus.PENDING, index=True
    )
    # Offset di reminder che ha generato l'invio (NULL = notifica di sistema).
    offset_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default=DeadlineSeverity.INFO)

    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    deadline: Mapped[Deadline | None] = relationship(back_populates="notifications")
    user: Mapped[User] = relationship()
