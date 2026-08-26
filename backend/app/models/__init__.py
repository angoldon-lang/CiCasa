"""Registro dei modelli ORM.

L'import esplicito garantisce che Alembic e `Base.metadata` vedano tutte le
tabelle, indipendentemente dall'ordine di import dei moduli applicativi.
"""

from app.db.base_class import Base
from app.models.audit import AuditLog, SystemJobRun
from app.models.deadline import (
    ALLOWED_REMINDER_OFFSETS,
    DEFAULT_REMINDER_OFFSETS,
    Deadline,
    Notification,
    NotificationPreference,
)
from app.models.document import (
    Document,
    DocumentCategory,
    DocumentTag,
    DocumentVersion,
    FileBlob,
    Tag,
)
from app.models.property import (
    CondoItem,
    DeviceAsset,
    DeviceDocument,
    MaintenanceRecord,
    Property,
    PropertyOccupant,
    SmartIntegration,
    UtilityBill,
    UtilityContract,
)
from app.models.tax import (
    STANDARD_TAX_CATEGORIES,
    ExportJob,
    TaxCategory,
    TaxDocument,
    TaxYear,
)
from app.models.user import AccessGrant, FamilyMember, User, WebAuthnCredential

__all__ = [
    "ALLOWED_REMINDER_OFFSETS",
    "DEFAULT_REMINDER_OFFSETS",
    "STANDARD_TAX_CATEGORIES",
    "AccessGrant",
    "AuditLog",
    "Base",
    "CondoItem",
    "Deadline",
    "DeviceAsset",
    "DeviceDocument",
    "Document",
    "DocumentCategory",
    "DocumentTag",
    "DocumentVersion",
    "ExportJob",
    "FamilyMember",
    "FileBlob",
    "MaintenanceRecord",
    "Notification",
    "NotificationPreference",
    "Property",
    "PropertyOccupant",
    "SmartIntegration",
    "SystemJobRun",
    "Tag",
    "TaxCategory",
    "TaxDocument",
    "TaxYear",
    "User",
    "UtilityBill",
    "UtilityContract",
    "WebAuthnCredential",
]
