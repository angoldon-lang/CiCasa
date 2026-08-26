"""Enumerazioni condivise fra ORM, schemi API e frontend."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"  # Admin famiglia: configura tutto
    ADULT = "adult"  # Adulto: gestisce documenti e case autorizzate
    READER = "reader"  # Lettore: sola consultazione
    MINOR = "minor"  # Minore: accesso limitato
    TECH_GUEST = "tech_guest"  # Ospite tecnico: solo inventario/manutenzioni


class Permission(StrEnum):
    READ = "read"
    UPLOAD = "upload"
    EDIT = "edit"
    EXPORT = "export"
    DELETE = "delete"


class DataClass(StrEnum):
    """Classificazione del dato, guida cifratura e restrizioni d'accesso."""

    PUBLIC_HOME = "public_home"  # Manuali, schede tecniche
    PERSONAL = "personal"  # Identita', assicurazioni, scuola
    FINANCIAL = "financial"  # Banche, mutui, dichiarazioni
    HEALTH = "health"  # Spese mediche, referti


class FamilyRole(StrEnum):
    ADULT = "adult"
    CHILD = "child"
    OTHER = "other"


class PropertyType(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    RENTED = "rented"
    INVESTMENT = "investment"
    OTHER = "other"


class UtilityType(StrEnum):
    ELECTRICITY = "electricity"
    GAS = "gas"
    WATER = "water"
    INTERNET = "internet"
    PHONE = "phone"
    WASTE = "waste"
    HEATING = "heating"
    OTHER = "other"


class PaymentStatus(StrEnum):
    UNPAID = "unpaid"
    PAID = "paid"
    SCHEDULED = "scheduled"
    OVERDUE = "overdue"
    DISPUTED = "disputed"


class CondoItemType(StrEnum):
    INSTALLMENT = "installment"  # Rata condominiale
    MINUTES = "minutes"  # Verbale assemblea
    ASSEMBLY = "assembly"  # Convocazione assemblea
    COMMUNICATION = "communication"
    OTHER = "other"


class DeviceCategory(StrEnum):
    TV = "tv"
    FRIDGE = "fridge"
    WASHING_MACHINE = "washing_machine"
    DISHWASHER = "dishwasher"
    OVEN = "oven"
    BOILER = "boiler"
    AIR_CONDITIONER = "air_conditioner"
    ROUTER = "router"
    ALARM = "alarm"
    COMPUTER = "computer"
    PHOTOVOLTAIC = "photovoltaic"
    OTHER = "other"


class DeadlineStatus(StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"


class DeadlineSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    URGENT = "urgent"


class DeadlineSource(StrEnum):
    MANUAL = "manual"
    UTILITY = "utility"
    CONDO = "condo"
    DEVICE = "device"
    DOCUMENT = "document"
    TAX = "tax"
    MAINTENANCE = "maintenance"


class RecurrenceRule(StrEnum):
    NONE = "none"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    BIANNUAL = "biannual"
    ANNUAL = "annual"
    CUSTOM = "custom"


class TaxCollectionStatus(StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    READY = "ready"
    SUBMITTED = "submitted"
    ARCHIVED = "archived"


class TaxVerificationStatus(StrEnum):
    TO_CHECK = "to_check"
    VALID = "valid"
    EXCLUDED = "excluded"
    DUPLICATE = "duplicate"


class TaxDocumentKind(StrEnum):
    PDF = "pdf"
    PHOTO = "photo"
    RECEIPT = "receipt"
    INVOICE = "invoice"
    CU = "cu"
    F24 = "f24"
    DECLARATION = "declaration"
    OTHER = "other"


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    TELEGRAM = "telegram"
    WEB_PUSH = "web_push"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    READ = "read"


class ExportStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"


class AuditAction(StrEnum):
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    UPLOAD = "upload"
    DOWNLOAD = "download"
    PREVIEW = "preview"
    EXPORT = "export"
    PERMISSION_CHANGE = "permission_change"
    BACKUP = "backup"
    NOTIFY = "notify"
    INTEGRITY_CHECK = "integrity_check"


class MaintenanceStatus(StrEnum):
    PLANNED = "planned"
    DONE = "done"
    SKIPPED = "skipped"
