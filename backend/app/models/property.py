"""Modulo Casa: abitazioni, utenze, condominio, inventario, smart home."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IdMixin, TimestampMixin
from app.models.enums import (
    CondoItemType,
    DeviceCategory,
    MaintenanceStatus,
    PaymentStatus,
    PropertyType,
    UtilityType,
)

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.user import FamilyMember


class Property(IdMixin, TimestampMixin, Base):
    """Abitazione gestita. Tutti i dati di casa vi si agganciano."""

    __tablename__ = "properties"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    property_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PropertyType.PRIMARY
    )

    # Indirizzo strutturato.
    street: Mapped[str | None] = mapped_column(String(180), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(12), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    province: Mapped[str | None] = mapped_column(String(4), nullable=True)
    country: Mapped[str] = mapped_column(String(60), nullable=False, default="Italia")

    # Amministratore di condominio / referente.
    admin_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    admin_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    admin_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    admin_pec: Mapped[str | None] = mapped_column(String(255), nullable=True)

    color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    occupants: Mapped[list[PropertyOccupant]] = relationship(
        back_populates="property", cascade="all, delete-orphan"
    )
    utility_bills: Mapped[list[UtilityBill]] = relationship(
        back_populates="property", cascade="all, delete-orphan"
    )
    condo_items: Mapped[list[CondoItem]] = relationship(
        back_populates="property", cascade="all, delete-orphan"
    )
    devices: Mapped[list[DeviceAsset]] = relationship(
        back_populates="property", cascade="all, delete-orphan"
    )
    documents: Mapped[list[Document]] = relationship(back_populates="property")

    @property
    def full_address(self) -> str:
        parts = [self.street, self.postal_code, self.city, self.province]
        return ", ".join(p for p in parts if p)


class PropertyOccupant(IdMixin, TimestampMixin, Base):
    """Collegamento fra abitazione e membro della famiglia."""

    __tablename__ = "property_occupants"
    __table_args__ = (Index("ix_occupant_unique", "property_id", "member_id", unique=True),)

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("family_members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # 'owner' | 'occupant' | 'tenant'
    relation: Mapped[str] = mapped_column(String(20), nullable=False, default="owner")
    share_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    property: Mapped[Property] = relationship(back_populates="occupants")
    member: Mapped[FamilyMember] = relationship()


class UtilityContract(IdMixin, TimestampMixin, Base):
    """Contratto di fornitura: raggruppa le bollette e ne eredita i default."""

    __tablename__ = "utility_contracts"

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    utility_type: Mapped[str] = mapped_column(String(20), nullable=False, default=UtilityType.OTHER)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    supplier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    customer_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # POD (energia elettrica) / PDR (gas) / matricola contatore acqua.
    supply_point: Mapped[str | None] = mapped_column(String(60), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(12), nullable=True)  # kWh, Smc, mc
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    property: Mapped[Property] = relationship()
    bills: Mapped[list[UtilityBill]] = relationship(back_populates="contract")


class UtilityBill(IdMixin, TimestampMixin, Base):
    """Bolletta: importo, periodo, consumo, stato pagamento e allegato."""

    __tablename__ = "utility_bills"
    __table_args__ = (
        Index("ix_bill_property_period", "property_id", "period_start"),
        Index("ix_bill_type_period", "utility_type", "period_start"),
    )

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contract_id: Mapped[int | None] = mapped_column(
        ForeignKey("utility_contracts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )

    utility_type: Mapped[str] = mapped_column(String(20), nullable=False, default=UtilityType.OTHER)
    supplier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(80), nullable=True)

    period_start: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)

    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    consumption: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    consumption_unit: Mapped[str | None] = mapped_column(String(12), nullable=True)

    payment_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PaymentStatus.UNPAID, index=True
    )
    paid_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    property: Mapped[Property] = relationship(back_populates="utility_bills")
    contract: Mapped[UtilityContract | None] = relationship(back_populates="bills")
    document: Mapped[Document | None] = relationship()


class CondoItem(IdMixin, TimestampMixin, Base):
    """Voce condominiale: rata, verbale, assemblea o comunicazione."""

    __tablename__ = "condo_items"
    __table_args__ = (Index("ix_condo_property_due", "property_id", "due_date"),)

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )

    item_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CondoItemType.INSTALLMENT
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    fiscal_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    payment_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PaymentStatus.UNPAID
    )
    paid_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    property: Mapped[Property] = relationship(back_populates="condo_items")
    document: Mapped[Document | None] = relationship()


class DeviceAsset(IdMixin, TimestampMixin, Base):
    """Inventario: elettrodomestici, elettronica, impianti."""

    __tablename__ = "device_assets"
    __table_args__ = (Index("ix_device_property_room", "property_id", "room"),)

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True
    )

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    room: Mapped[str | None] = mapped_column(String(80), nullable=True)
    category: Mapped[str] = mapped_column(
        String(30), nullable=False, default=DeviceCategory.OTHER, index=True
    )
    brand: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)

    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(120), nullable=True)

    warranty_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warranty_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    extended_warranty_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    is_smart: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_disposed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    property: Mapped[Property] = relationship(back_populates="devices")
    documents: Mapped[list[DeviceDocument]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    maintenances: Mapped[list[MaintenanceRecord]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    integration: Mapped[SmartIntegration | None] = relationship(
        back_populates="device", cascade="all, delete-orphan", uselist=False
    )


class DeviceDocument(IdMixin, TimestampMixin, Base):
    """Allegato di un dispositivo: scontrino, fattura, garanzia, manuale, foto."""

    __tablename__ = "device_documents"
    __table_args__ = (Index("ix_device_document_unique", "device_id", "document_id", unique=True),)

    device_id: Mapped[int] = mapped_column(
        ForeignKey("device_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # 'receipt' | 'invoice' | 'warranty' | 'manual' | 'photo' | 'other'
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="other")

    device: Mapped[DeviceAsset] = relationship(back_populates="documents")
    document: Mapped[Document] = relationship()


class MaintenanceRecord(IdMixin, TimestampMixin, Base):
    """Manutenzione periodica o intervento su un dispositivo/impianto."""

    __tablename__ = "maintenance_records"

    device_id: Mapped[int] = mapped_column(
        ForeignKey("device_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    scheduled_for: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    performed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=MaintenanceStatus.PLANNED
    )
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    technician: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Mesi fra un intervento e il successivo (NULL = una tantum).
    recurrence_months: Mapped[int | None] = mapped_column(Integer, nullable=True)

    device: Mapped[DeviceAsset] = relationship(back_populates="maintenances")


class SmartIntegration(IdMixin, TimestampMixin, Base):
    """Aggancio di un dispositivo dell'inventario a Home Assistant o MQTT."""

    __tablename__ = "smart_integrations"

    device_id: Mapped[int] = mapped_column(
        ForeignKey("device_assets.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    # 'home_assistant' | 'mqtt' | 'http'
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="home_assistant")
    entity_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    mqtt_topic: Mapped[str | None] = mapped_column(String(180), nullable=True)
    api_endpoint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Ultimo stato letto dal gateway (cache, non fonte di verita').
    last_state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    device: Mapped[DeviceAsset] = relationship(back_populates="integration")
