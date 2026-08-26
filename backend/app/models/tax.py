"""Modulo fiscale: raccolta annuale per familiare ed export commercialista."""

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
    ExportStatus,
    TaxCollectionStatus,
    TaxDocumentKind,
    TaxVerificationStatus,
)

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.user import FamilyMember, User

# Set standard di categorie fiscali (modificabile dall'amministratore).
# Il codice numerico determina anche il nome della cartella nello ZIP.
STANDARD_TAX_CATEGORIES: list[tuple[str, str, bool]] = [
    ("00", "Dichiarazioni Precedenti", False),
    ("01", "CU Redditi Lavoro", True),
    ("02", "Spese Mediche", True),
    ("03", "Farmaci Scontrini Parlanti", True),
    ("04", "Mutuo Interessi", True),
    ("05", "Ristrutturazioni Edilizie", True),
    ("06", "Ecobonus Bonus Casa", True),
    ("07", "Spese Scolastiche", True),
    ("08", "Assicurazioni", True),
    ("09", "Donazioni", True),
    ("10", "Previdenza Complementare", True),
    ("11", "Affitti Locazioni", True),
    ("12", "F24 Imposte", False),
    ("99", "Altro", False),
]


class TaxCategory(IdMixin, TimestampMixin, Base):
    """Categoria fiscale standard, es. `02_Spese_Mediche`."""

    __tablename__ = "tax_categories"

    code: Mapped[str] = mapped_column(String(4), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Detraibile/deducibile: guida il campo "detraibilita'" in fase di upload.
    is_deductible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    documents: Mapped[list[TaxDocument]] = relationship(back_populates="category")

    @property
    def folder_name(self) -> str:
        """Nome cartella nello ZIP: `02_Spese_Mediche`."""
        safe = "_".join(part for part in self.name.replace("/", "-").split())
        return f"{self.code}_{safe}"


class TaxYear(IdMixin, TimestampMixin, Base):
    """Raccolta fiscale di un familiare per un anno d'imposta."""

    __tablename__ = "tax_years"
    __table_args__ = (
        UniqueConstraint("member_id", "year", name="uq_tax_year_member"),
        Index("ix_tax_year_status", "year", "status"),
    )

    member_id: Mapped[int] = mapped_column(
        ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TaxCollectionStatus.OPEN
    )
    accountant_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    member: Mapped[FamilyMember] = relationship(back_populates="tax_years")
    documents: Mapped[list[TaxDocument]] = relationship(
        back_populates="tax_year", cascade="all, delete-orphan"
    )
    exports: Mapped[list[ExportJob]] = relationship(back_populates="tax_year")


class TaxDocument(IdMixin, TimestampMixin, Base):
    """Documento fiscale collegato a una raccolta annuale."""

    __tablename__ = "tax_documents"
    __table_args__ = (
        Index("ix_tax_document_year_category", "tax_year_id", "category_id"),
        UniqueConstraint("tax_year_id", "document_id", name="uq_tax_year_document"),
    )

    tax_year_id: Mapped[int] = mapped_column(
        ForeignKey("tax_years.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("tax_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )

    kind: Mapped[str] = mapped_column(String(20), nullable=False, default=TaxDocumentKind.OTHER)
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(150), nullable=True)

    is_deductible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TaxVerificationStatus.TO_CHECK, index=True
    )
    accountant_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    tax_year: Mapped[TaxYear] = relationship(back_populates="documents")
    category: Mapped[TaxCategory] = relationship(back_populates="documents")
    document: Mapped[Document] = relationship()

    @property
    def is_exportable(self) -> bool:
        """Escludi dallo ZIP i documenti marcati come esclusi o duplicati."""
        return self.verification_status not in (
            TaxVerificationStatus.EXCLUDED,
            TaxVerificationStatus.DUPLICATE,
        )


class ExportJob(IdMixin, TimestampMixin, Base):
    """ZIP generato per il commercialista, tracciato e a scadenza."""

    __tablename__ = "export_jobs"

    uid: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    tax_year_id: Mapped[int | None] = mapped_column(
        ForeignKey("tax_years.id", ondelete="SET NULL"), nullable=True, index=True
    )
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("family_members.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ExportStatus.PENDING, index=True
    )
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Percorso relativo a EXPORTS_DIR: mai assoluto.
    relative_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    excluded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    is_encrypted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tax_year: Mapped[TaxYear | None] = relationship(back_populates="exports")
    member: Mapped[FamilyMember | None] = relationship()
    requested_by: Mapped[User | None] = relationship()
