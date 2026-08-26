"""Schemi dello scadenziario e delle notifiche."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.models.deadline import ALLOWED_REMINDER_OFFSETS
from app.models.enums import (
    DeadlineSeverity,
    DeadlineSource,
    DeadlineStatus,
    NotificationChannel,
    NotificationStatus,
    RecurrenceRule,
)
from app.schemas.common import ORMModel


def _validate_offsets(value: list[int]) -> list[int]:
    invalid = [v for v in value if v not in ALLOWED_REMINDER_OFFSETS]
    if invalid:
        allowed = ", ".join(str(o) for o in ALLOWED_REMINDER_OFFSETS)
        raise ValueError(f"Anticipi non ammessi: {invalid}. Valori validi: {allowed}.")
    return sorted(set(value), reverse=True)


class DeadlineBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    due_date: date
    severity: DeadlineSeverity = DeadlineSeverity.INFO
    property_id: int | None = None
    member_id: int | None = None
    document_id: int | None = None
    assignee_id: int | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    recurrence: RecurrenceRule = RecurrenceRule.NONE
    recurrence_interval_days: int | None = Field(default=None, ge=1, le=3650)
    recurrence_until: date | None = None
    reminder_offsets: list[int] = Field(default_factory=lambda: [30, 7, 1])

    @field_validator("reminder_offsets")
    @classmethod
    def _offsets(cls, value: list[int]) -> list[int]:
        return _validate_offsets(value)


class DeadlineCreate(DeadlineBase):
    pass


class DeadlineUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    due_date: date | None = None
    status: DeadlineStatus | None = None
    severity: DeadlineSeverity | None = None
    property_id: int | None = None
    member_id: int | None = None
    assignee_id: int | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    recurrence: RecurrenceRule | None = None
    recurrence_interval_days: int | None = Field(default=None, ge=1, le=3650)
    recurrence_until: date | None = None
    reminder_offsets: list[int] | None = None

    @field_validator("reminder_offsets")
    @classmethod
    def _offsets(cls, value: list[int] | None) -> list[int] | None:
        return _validate_offsets(value) if value is not None else None


class DeadlineRead(ORMModel):
    id: int
    title: str
    description: str | None
    due_date: date
    status: DeadlineStatus
    severity: DeadlineSeverity
    effective_severity: str | None = None
    days_left: int | None = None
    source_type: DeadlineSource
    source_id: int | None
    auto_generated: bool
    property_id: int | None
    property_name: str | None = None
    member_id: int | None
    member_name: str | None = None
    document_id: int | None
    assignee_id: int | None
    amount: Decimal | None
    recurrence: RecurrenceRule
    recurrence_interval_days: int | None
    recurrence_until: date | None
    reminder_offsets: list[int]
    completed_at: datetime | None
    created_at: datetime


class DeadlinePostpone(BaseModel):
    new_date: date
    reason: str | None = Field(default=None, max_length=255)


class CalendarBucket(BaseModel):
    """Raggruppamento della timeline: entro 30/60/90 giorni e oltre."""

    label: str
    from_days: int
    to_days: int | None
    count: int
    total_amount: Decimal
    items: list[DeadlineRead]


class DeadlineCalendar(BaseModel):
    reference_date: date
    overdue: list[DeadlineRead]
    buckets: list[CalendarBucket]
    total_open: int


class NotificationRead(ORMModel):
    id: int
    channel: NotificationChannel
    status: NotificationStatus
    title: str
    body: str
    link: str | None
    severity: str
    deadline_id: int | None
    sent_at: datetime | None
    read_at: datetime | None
    created_at: datetime


class NotificationPreferenceRead(ORMModel):
    in_app_enabled: bool
    email_enabled: bool
    telegram_enabled: bool
    web_push_enabled: bool
    email_address: str | None
    telegram_chat_id: str | None
    default_reminder_offsets: list[int]
    quiet_hours_start: str | None
    quiet_hours_end: str | None


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    telegram_enabled: bool | None = None
    web_push_enabled: bool | None = None
    email_address: str | None = Field(default=None, max_length=255)
    telegram_chat_id: str | None = Field(default=None, max_length=60)
    default_reminder_offsets: list[int] | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @field_validator("default_reminder_offsets")
    @classmethod
    def _offsets(cls, value: list[int] | None) -> list[int] | None:
        return _validate_offsets(value) if value is not None else None


class NotificationTestRequest(BaseModel):
    channel: NotificationChannel = NotificationChannel.IN_APP
