"""Schemi del DMS: documenti, categorie, tag, ricerca."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import DataClass
from app.schemas.common import ORMModel


class TagRead(ORMModel):
    id: int
    name: str
    slug: str
    color: str | None


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str | None = Field(default=None, max_length=16)


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: int | None = None
    data_class: DataClass = DataClass.PERSONAL
    icon: str | None = Field(default=None, max_length=40)
    description: str | None = None


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    parent_id: int | None = None
    data_class: DataClass | None = None
    icon: str | None = Field(default=None, max_length=40)
    description: str | None = None


class CategoryRead(ORMModel):
    id: int
    name: str
    slug: str
    path: str
    depth: int
    parent_id: int | None
    icon: str | None
    data_class: DataClass
    is_system: bool


class CategoryNode(BaseModel):
    id: int
    name: str
    slug: str
    path: str
    depth: int
    parent_id: int | None
    icon: str | None
    data_class: str
    is_system: bool
    document_count: int = 0
    total_document_count: int = 0
    children: list[CategoryNode] = Field(default_factory=list)


CategoryNode.model_rebuild()


class DocumentMetadata(BaseModel):
    """Metadati inviati insieme al file in fase di upload."""

    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    category_id: int | None = None
    property_id: int | None = None
    owner_member_id: int | None = None
    document_date: date | None = None
    fiscal_year: int | None = Field(default=None, ge=1990, le=2200)
    amount: Decimal | None = Field(default=None, ge=0)
    issuer: str | None = Field(default=None, max_length=150)
    data_class: DataClass = DataClass.PERSONAL
    tags: list[str] = Field(default_factory=list)
    # Se valorizzata, genera automaticamente una scadenza per il documento
    # (carta d'identita', passaporto, patente, polizza...).
    expires_at: date | None = None


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    category_id: int | None = None
    property_id: int | None = None
    owner_member_id: int | None = None
    document_date: date | None = None
    fiscal_year: int | None = Field(default=None, ge=1990, le=2200)
    amount: Decimal | None = Field(default=None, ge=0)
    issuer: str | None = Field(default=None, max_length=150)
    data_class: DataClass | None = None
    tags: list[str] | None = None
    expires_at: date | None = None
    is_archived: bool | None = None
    is_duplicate: bool | None = None


class BlobRead(ORMModel):
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    is_encrypted: bool
    has_preview: bool = False


class DocumentRead(ORMModel):
    id: int
    uid: str
    title: str
    description: str | None
    category_id: int | None
    category_path: str | None = None
    property_id: int | None
    property_name: str | None = None
    owner_member_id: int | None
    owner_member_name: str | None = None
    document_date: date | None
    fiscal_year: int | None
    amount: Decimal | None
    issuer: str | None
    data_class: DataClass
    version: int
    is_archived: bool
    is_duplicate: bool
    ocr_status: str
    tags: list[TagRead] = Field(default_factory=list)
    file: BlobRead | None = None
    created_at: datetime
    updated_at: datetime


class DocumentSearchParams(BaseModel):
    """Filtri della ricerca globale (nome, categoria, persona, casa, anno, tag)."""

    q: str | None = None
    category_id: int | None = None
    # Include anche le sottocategorie del ramo selezionato.
    include_subcategories: bool = True
    property_id: int | None = None
    owner_member_id: int | None = None
    fiscal_year: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    tags: list[str] = Field(default_factory=list)
    data_class: DataClass | None = None
    mime_type: str | None = None
    is_archived: bool | None = False
    # 'recent' | 'date' | 'title' | 'size'
    sort: str = Field(default="recent", pattern="^(recent|date|title|size)$")


class UploadResult(BaseModel):
    document: DocumentRead
    duplicate_of: int | None = None
    warning: str | None = None


class DocumentStats(BaseModel):
    total: int
    by_category: dict[str, int]
    by_month: dict[str, int]
    missing_metadata: int
    to_verify: int
    storage_bytes: int
    recent: list[DocumentRead]
