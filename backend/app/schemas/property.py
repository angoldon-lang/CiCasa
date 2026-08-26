"""Schemi del modulo Casa: abitazioni, utenze, condominio, inventario."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.models.enums import (
    CondoItemType,
    DeviceCategory,
    MaintenanceStatus,
    PaymentStatus,
    PropertyType,
    UtilityType,
)
from app.schemas.common import ORMModel


# ------------------------------------------------------------------ abitazione
class PropertyBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    property_type: PropertyType = PropertyType.PRIMARY
    street: str | None = Field(default=None, max_length=180)
    postal_code: str | None = Field(default=None, max_length=12)
    city: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=4)
    country: str = "Italia"
    admin_name: str | None = Field(default=None, max_length=120)
    admin_email: EmailStr | None = None
    admin_phone: str | None = Field(default=None, max_length=40)
    admin_pec: EmailStr | None = None
    color: str | None = Field(default=None, max_length=16)
    notes: str | None = None


class PropertyCreate(PropertyBase):
    occupant_ids: list[int] = Field(default_factory=list)


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    property_type: PropertyType | None = None
    street: str | None = Field(default=None, max_length=180)
    postal_code: str | None = Field(default=None, max_length=12)
    city: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=4)
    country: str | None = None
    admin_name: str | None = Field(default=None, max_length=120)
    admin_email: EmailStr | None = None
    admin_phone: str | None = Field(default=None, max_length=40)
    admin_pec: EmailStr | None = None
    color: str | None = Field(default=None, max_length=16)
    notes: str | None = None
    is_archived: bool | None = None
    occupant_ids: list[int] | None = None


class OccupantRead(ORMModel):
    member_id: int
    relation: str
    display_name: str | None = None


class PropertyRead(ORMModel):
    id: int
    name: str
    property_type: PropertyType
    street: str | None
    postal_code: str | None
    city: str | None
    province: str | None
    country: str
    full_address: str
    admin_name: str | None
    admin_email: str | None
    admin_phone: str | None
    admin_pec: str | None
    color: str | None
    notes: str | None
    is_archived: bool
    created_at: datetime


class PropertyDetail(PropertyRead):
    occupants: list[OccupantRead] = Field(default_factory=list)
    device_count: int = 0
    document_count: int = 0
    open_deadlines: int = 0
    year_utilities_cost: Decimal = Decimal("0")


# --------------------------------------------------------------------- utenze
class UtilityContractBase(BaseModel):
    utility_type: UtilityType = UtilityType.OTHER
    label: str | None = Field(default=None, max_length=120)
    supplier: str | None = Field(default=None, max_length=120)
    customer_code: str | None = Field(default=None, max_length=80)
    supply_point: str | None = Field(default=None, max_length=60)
    start_date: date | None = None
    end_date: date | None = None
    renewal_date: date | None = None
    unit: str | None = Field(default=None, max_length=12)
    notes: str | None = None
    is_active: bool = True


class UtilityContractCreate(UtilityContractBase):
    pass


class UtilityContractUpdate(BaseModel):
    utility_type: UtilityType | None = None
    label: str | None = None
    supplier: str | None = None
    customer_code: str | None = None
    supply_point: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    renewal_date: date | None = None
    unit: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class UtilityContractRead(ORMModel):
    id: int
    property_id: int
    utility_type: UtilityType
    label: str | None
    supplier: str | None
    customer_code: str | None
    supply_point: str | None
    start_date: date | None
    end_date: date | None
    renewal_date: date | None
    unit: str | None
    is_active: bool


class UtilityBillBase(BaseModel):
    utility_type: UtilityType = UtilityType.OTHER
    supplier: str | None = Field(default=None, max_length=120)
    invoice_number: str | None = Field(default=None, max_length=80)
    period_start: date | None = None
    period_end: date | None = None
    issue_date: date | None = None
    due_date: date | None = None
    amount: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    consumption: Decimal | None = Field(default=None, ge=0)
    consumption_unit: str | None = Field(default=None, max_length=12)
    payment_status: PaymentStatus = PaymentStatus.UNPAID
    paid_at: date | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _check_period(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("La fine del periodo precede l'inizio.")
        return self


class UtilityBillCreate(UtilityBillBase):
    property_id: int
    contract_id: int | None = None
    document_id: int | None = None


class UtilityBillUpdate(BaseModel):
    utility_type: UtilityType | None = None
    supplier: str | None = None
    invoice_number: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    issue_date: date | None = None
    due_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    consumption: Decimal | None = Field(default=None, ge=0)
    consumption_unit: str | None = None
    payment_status: PaymentStatus | None = None
    paid_at: date | None = None
    notes: str | None = None
    contract_id: int | None = None
    document_id: int | None = None


class UtilityBillRead(ORMModel):
    id: int
    property_id: int
    contract_id: int | None
    document_id: int | None
    utility_type: UtilityType
    supplier: str | None
    invoice_number: str | None
    period_start: date | None
    period_end: date | None
    issue_date: date | None
    due_date: date | None
    amount: Decimal
    consumption: Decimal | None
    consumption_unit: str | None
    payment_status: PaymentStatus
    paid_at: date | None
    notes: str | None
    created_at: datetime


# ----------------------------------------------------------------- condominio
class CondoItemBase(BaseModel):
    item_type: CondoItemType = CondoItemType.INSTALLMENT
    title: str = Field(min_length=1, max_length=180)
    description: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    due_date: date | None = None
    event_date: date | None = None
    fiscal_year: int | None = Field(default=None, ge=1990, le=2200)
    payment_status: PaymentStatus = PaymentStatus.UNPAID
    paid_at: date | None = None


class CondoItemCreate(CondoItemBase):
    property_id: int
    document_id: int | None = None


class CondoItemUpdate(BaseModel):
    item_type: CondoItemType | None = None
    title: str | None = Field(default=None, max_length=180)
    description: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    due_date: date | None = None
    event_date: date | None = None
    fiscal_year: int | None = None
    payment_status: PaymentStatus | None = None
    paid_at: date | None = None
    document_id: int | None = None


class CondoItemRead(ORMModel):
    id: int
    property_id: int
    document_id: int | None
    item_type: CondoItemType
    title: str
    description: str | None
    amount: Decimal | None
    due_date: date | None
    event_date: date | None
    fiscal_year: int | None
    payment_status: PaymentStatus
    paid_at: date | None
    created_at: datetime


# ----------------------------------------------------------------- inventario
class DeviceBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    room: str | None = Field(default=None, max_length=80)
    category: DeviceCategory = DeviceCategory.OTHER
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0)
    vendor: str | None = Field(default=None, max_length=120)
    warranty_months: int | None = Field(default=None, ge=0, le=600)
    warranty_expires_at: date | None = None
    extended_warranty_expires_at: date | None = None
    is_smart: bool = False
    notes: str | None = None


class DeviceCreate(DeviceBase):
    property_id: int


class DeviceUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=150)
    room: str | None = Field(default=None, max_length=80)
    category: DeviceCategory | None = None
    brand: str | None = None
    model: str | None = None
    serial_number: str | None = None
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0)
    vendor: str | None = None
    warranty_months: int | None = Field(default=None, ge=0, le=600)
    warranty_expires_at: date | None = None
    extended_warranty_expires_at: date | None = None
    is_smart: bool | None = None
    notes: str | None = None
    is_disposed: bool | None = None
    property_id: int | None = None


class DeviceDocumentLink(BaseModel):
    document_id: int
    role: str = Field(default="other", pattern="^(receipt|invoice|warranty|manual|photo|other)$")


class DeviceDocumentRead(ORMModel):
    id: int
    document_id: int
    role: str
    title: str | None = None


class DeviceRead(ORMModel):
    id: int
    property_id: int
    name: str
    room: str | None
    category: DeviceCategory
    brand: str | None
    model: str | None
    serial_number: str | None
    purchase_date: date | None
    purchase_price: Decimal | None
    vendor: str | None
    warranty_months: int | None
    warranty_expires_at: date | None
    extended_warranty_expires_at: date | None
    is_smart: bool
    is_disposed: bool
    notes: str | None
    created_at: datetime


class DeviceDetail(DeviceRead):
    documents: list[DeviceDocumentRead] = Field(default_factory=list)
    maintenances: list[MaintenanceRead] = Field(default_factory=list)
    integration: SmartIntegrationRead | None = None
    warranty_days_left: int | None = None


class MaintenanceBase(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    scheduled_for: date | None = None
    performed_at: date | None = None
    status: MaintenanceStatus = MaintenanceStatus.PLANNED
    cost: Decimal | None = Field(default=None, ge=0)
    technician: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    recurrence_months: int | None = Field(default=None, ge=1, le=120)


class MaintenanceCreate(MaintenanceBase):
    pass


class MaintenanceUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=180)
    scheduled_for: date | None = None
    performed_at: date | None = None
    status: MaintenanceStatus | None = None
    cost: Decimal | None = Field(default=None, ge=0)
    technician: str | None = None
    notes: str | None = None
    recurrence_months: int | None = Field(default=None, ge=1, le=120)


class MaintenanceRead(ORMModel):
    id: int
    device_id: int
    title: str
    scheduled_for: date | None
    performed_at: date | None
    status: MaintenanceStatus
    cost: Decimal | None
    technician: str | None
    notes: str | None
    recurrence_months: int | None


class SmartIntegrationWrite(BaseModel):
    provider: str = Field(default="home_assistant", pattern="^(home_assistant|mqtt|http)$")
    entity_id: str | None = Field(default=None, max_length=180)
    mqtt_topic: str | None = Field(default=None, max_length=180)
    api_endpoint: str | None = Field(default=None, max_length=255)
    config: dict | None = None

    @model_validator(mode="after")
    def _needs_target(self):
        if not any((self.entity_id, self.mqtt_topic, self.api_endpoint)):
            raise ValueError(
                "Indicare almeno un riferimento: entity_id, mqtt_topic o api_endpoint."
            )
        return self


class SmartIntegrationRead(ORMModel):
    id: int
    device_id: int
    provider: str
    entity_id: str | None
    mqtt_topic: str | None
    api_endpoint: str | None
    last_state: str | None
    last_attributes: dict | None
    last_seen_at: datetime | None


DeviceDetail.model_rebuild()
