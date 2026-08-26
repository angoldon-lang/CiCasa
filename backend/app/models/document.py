"""DMS: categorie multilivello, documenti, blob su disco, tag, versioni."""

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
from app.models.enums import DataClass

if TYPE_CHECKING:
    from app.models.property import Property
    from app.models.user import FamilyMember, User


class DocumentCategory(IdMixin, TimestampMixin, Base):
    """Nodo dell'albero categorie. Profondita' arbitraria (>= 3 livelli)."""

    __tablename__ = "document_categories"
    __table_args__ = (
        UniqueConstraint("parent_id", "slug", name="uq_category_parent_slug"),
        Index("ix_category_path", "path"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_categories.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # Percorso materializzato ("famiglia/andrea/identita"), per ricerca e breadcrumb.
    path: Mapped[str] = mapped_column(String(600), nullable=False, default="")
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    icon: Mapped[str | None] = mapped_column(String(40), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_class: Mapped[str] = mapped_column(String(20), nullable=False, default=DataClass.PERSONAL)
    # Le categorie di sistema non sono cancellabili, solo rinominabili.
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    parent: Mapped[DocumentCategory | None] = relationship(
        back_populates="children", remote_side="DocumentCategory.id"
    )
    children: Mapped[list[DocumentCategory]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="DocumentCategory.position",
    )
    documents: Mapped[list[Document]] = relationship(back_populates="category")


class Tag(IdMixin, TimestampMixin, Base):
    """Tag trasversale (urgente, pagato, garanzia, fiscale, ...)."""

    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    color: Mapped[str | None] = mapped_column(String(16), nullable=True)


class DocumentTag(Base):
    """Associazione molti-a-molti documento/tag."""

    __tablename__ = "document_tags"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class FileBlob(IdMixin, TimestampMixin, Base):
    """Contenuto binario su file system, eventualmente cifrato.

    Il percorso e' sempre relativo a `DOCUMENTS_DIR`: mai assoluto, per
    consentire la migrazione Mac -> NAS senza riscrivere il database.
    """

    __tablename__ = "file_blobs"
    __table_args__ = (Index("ix_blob_sha256", "sha256"),)

    uid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(
        String(120), nullable=False, default="application/octet-stream"
    )

    # Hash e dimensione si riferiscono SEMPRE al contenuto in chiaro.
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_encrypted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wrapped_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    nonce: Mapped[str | None] = mapped_column(String(32), nullable=True)

    preview_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    preview_generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    documents: Mapped[list[Document]] = relationship(back_populates="blob")


class Document(IdMixin, TimestampMixin, Base):
    """Metadati di un documento archiviato."""

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_document_search", "title", "document_date"),
        Index("ix_document_scope", "property_id", "owner_member_id", "category_id"),
    )

    uid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    blob_id: Mapped[int] = mapped_column(
        ForeignKey("file_blobs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    property_id: Mapped[int | None] = mapped_column(
        ForeignKey("properties.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("family_members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    document_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    fiscal_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(150), nullable=True)

    data_class: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DataClass.PERSONAL, index=True
    )

    # Testo estratto da OCR (Fase 2), usato per la ricerca full-text.
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extra_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    blob: Mapped[FileBlob] = relationship(back_populates="documents")
    category: Mapped[DocumentCategory | None] = relationship(back_populates="documents")
    property: Mapped[Property | None] = relationship(back_populates="documents")
    owner_member: Mapped[FamilyMember | None] = relationship(back_populates="documents")
    uploaded_by: Mapped[User | None] = relationship()
    tags: Mapped[list[Tag]] = relationship(secondary="document_tags", lazy="selectin")
    versions: Mapped[list[DocumentVersion]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentVersion.version.desc()",
    )


class DocumentVersion(IdMixin, TimestampMixin, Base):
    """Versione precedente di un documento sostituito (Fase 2)."""

    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version", name="uq_document_version"),)

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    blob_id: Mapped[int] = mapped_column(
        ForeignKey("file_blobs.id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    replaced_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    document: Mapped[Document] = relationship(back_populates="versions")
    blob: Mapped[FileBlob] = relationship()
