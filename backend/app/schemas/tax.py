"""Schemi del modulo fiscale ed export commercialista."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import (
    ExportStatus,
    TaxCollectionStatus,
    TaxDocumentKind,
    TaxVerificationStatus,
)
from app.schemas.common import ORMModel


class TaxCategoryRead(ORMModel):
    id: int
    code: str
    name: str
    description: str | None
    is_deductible: bool
    is_system: bool
    is_active: bool
    folder_name: str


class TaxCategoryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=4, pattern=r"^\d{2,4}$")
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    is_deductible: bool = False


class TaxCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = None
    is_deductible: bool | None = None
    is_active: bool | None = None


class TaxYearCreate(BaseModel):
    member_id: int
    year: int = Field(ge=1990, le=2200)
    accountant_name: str | None = Field(default=None, max_length=150)
    notes: str | None = None


class TaxYearUpdate(BaseModel):
    status: TaxCollectionStatus | None = None
    accountant_name: str | None = Field(default=None, max_length=150)
    notes: str | None = None
    submitted_at: date | None = None


class TaxYearRead(ORMModel):
    id: int
    member_id: int
    member_name: str | None = None
    year: int
    status: TaxCollectionStatus
    accountant_name: str | None
    notes: str | None
    submitted_at: date | None
    document_count: int = 0
    to_verify_count: int = 0
    total_amount: Decimal = Decimal("0")
    created_at: datetime


class TaxDocumentCreate(BaseModel):
    """Collega un documento gia' caricato alla raccolta fiscale."""

    document_id: int
    category_id: int
    kind: TaxDocumentKind = TaxDocumentKind.OTHER
    document_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    issuer: str | None = Field(default=None, max_length=150)
    is_deductible: bool = False
    accountant_notes: str | None = None


class TaxDocumentUpdate(BaseModel):
    category_id: int | None = None
    kind: TaxDocumentKind | None = None
    document_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    issuer: str | None = Field(default=None, max_length=150)
    is_deductible: bool | None = None
    verification_status: TaxVerificationStatus | None = None
    accountant_notes: str | None = None


class TaxDocumentRead(ORMModel):
    id: int
    tax_year_id: int
    category_id: int
    category_code: str | None = None
    category_name: str | None = None
    document_id: int
    document_title: str | None = None
    kind: TaxDocumentKind
    document_date: date | None
    amount: Decimal | None
    issuer: str | None
    is_deductible: bool
    verification_status: TaxVerificationStatus
    accountant_notes: str | None
    created_at: datetime


class TaxYearDetail(TaxYearRead):
    documents: list[TaxDocumentRead] = Field(default_factory=list)
    by_category: dict[str, dict] = Field(default_factory=dict)
    last_export: ExportJobRead | None = None


class ExportPreviewRow(BaseModel):
    tax_document_id: int
    document_id: int
    title: str
    category_code: str
    category_name: str
    document_date: date | None
    amount: Decimal | None
    issuer: str | None
    verification_status: str


class ExportPreview(BaseModel):
    tax_year_id: int
    year: int
    member_name: str
    status: str
    included: list[ExportPreviewRow]
    excluded: list[ExportPreviewRow]
    included_count: int
    excluded_count: int
    totals_by_category: dict[str, str]
    total_amount: str


class ExportRequest(BaseModel):
    tax_year_id: int


class ExportJobRead(ORMModel):
    id: int
    uid: str
    tax_year_id: int | None
    member_id: int | None
    member_name: str | None = None
    year: int
    status: ExportStatus
    filename: str | None
    size_bytes: int | None
    sha256: str | None
    document_count: int
    excluded_count: int
    total_amount: Decimal | None
    summary: dict | None
    error_message: str | None
    completed_at: datetime | None
    expires_at: datetime | None
    created_at: datetime


TaxYearDetail.model_rebuild()
