"""Schemi delle dashboard e dei report."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.deadline import DeadlineRead
from app.schemas.document import DocumentRead


class QuickStat(BaseModel):
    label: str
    value: str
    delta_percent: float | None = None
    trend: str | None = None  # 'up' | 'down' | 'flat'
    hint: str | None = None


class MonthlyPoint(BaseModel):
    period: str  # 'YYYY-MM'
    amount: Decimal = Decimal("0")
    consumption: Decimal | None = None
    count: int = 0


class SeriesByKey(BaseModel):
    key: str
    label: str
    total: Decimal
    points: list[MonthlyPoint] = Field(default_factory=list)


class HomeOverview(BaseModel):
    """Dati della Home dashboard, tutti in una sola chiamata."""

    generated_at: date
    stats: list[QuickStat]
    deadlines_30: list[DeadlineRead]
    deadlines_60: list[DeadlineRead]
    deadlines_90: list[DeadlineRead]
    overdue: list[DeadlineRead]
    recent_documents: list[DocumentRead]
    expiring_warranties: list[DeadlineRead]
    utilities_current_month: Decimal
    utilities_previous_month: Decimal
    utilities_delta_percent: float | None
    unpaid_bills_count: int
    unpaid_bills_amount: Decimal
    incomplete_tax_years: list[dict]
    unread_notifications: int


class UtilityAnalytics(BaseModel):
    period_from: date
    period_to: date
    total_amount: Decimal
    average_monthly: Decimal
    by_month: list[MonthlyPoint]
    by_utility_type: list[SeriesByKey]
    by_property: list[SeriesByKey]
    by_supplier: list[SeriesByKey]
    anomalies: list[dict]
    missing_periods: list[dict]


class DocumentAnalytics(BaseModel):
    total: int
    by_month: list[MonthlyPoint]
    by_category: list[SeriesByKey]
    by_data_class: dict[str, int]
    missing_metadata: int
    to_verify: int
    duplicates: int
    storage_bytes: int
    storage_by_kind: dict[str, int]
    recent: list[DocumentRead]


class TaxAnalytics(BaseModel):
    year: int
    by_member: list[dict]
    by_category: list[SeriesByKey]
    total_amount: Decimal
    to_verify: int
    collection_status: dict[str, int]
    last_export: dict | None


class DeadlineAnalytics(BaseModel):
    open_total: int
    overdue_total: int
    by_severity: dict[str, int]
    by_source: dict[str, int]
    by_month: list[MonthlyPoint]
    completion_rate_90d: float
