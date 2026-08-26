"""Inizializzazione dei dati di base al primo avvio.

Idempotente: puo' essere eseguito a ogni riavvio senza duplicare nulla.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.db.session import session_scope
from app.models.deadline import NotificationPreference
from app.models.document import Tag
from app.models.enums import (
    DeviceCategory,
    FamilyRole,
    PaymentStatus,
    PropertyType,
    UserRole,
    UtilityType,
)
from app.models.property import DeviceAsset, Property, PropertyOccupant, UtilityBill
from app.models.tax import STANDARD_TAX_CATEGORIES, TaxCategory, TaxYear
from app.models.user import FamilyMember, User
from app.services import categories as category_service
from app.services import deadlines as deadline_service

logger = get_logger(__name__)

# Tag trasversali di partenza (il PRD cita urgente, pagato, garanzia, fiscale).
DEFAULT_TAGS: list[tuple[str, str]] = [
    ("Urgente", "#dc2626"),
    ("Pagato", "#16a34a"),
    ("Da pagare", "#ea580c"),
    ("Garanzia", "#2563eb"),
    ("Fiscale", "#7c3aed"),
    ("Da verificare", "#ca8a04"),
    ("Archiviato", "#64748b"),
]


def seed_tax_categories(db: Session) -> int:
    created = 0
    for position, (code, name, deductible) in enumerate(STANDARD_TAX_CATEGORIES):
        if db.scalar(select(TaxCategory).where(TaxCategory.code == code)):
            continue
        db.add(
            TaxCategory(
                code=code,
                name=name,
                is_deductible=deductible,
                position=position,
                is_system=True,
            )
        )
        created += 1
    db.flush()
    return created


def seed_tags(db: Session) -> int:
    created = 0
    for name, color in DEFAULT_TAGS:
        slug = category_service.slugify(name)
        if db.scalar(select(Tag).where(Tag.slug == slug)):
            continue
        db.add(Tag(name=name, slug=slug, color=color))
        created += 1
    db.flush()
    return created


def create_first_admin(db: Session) -> User | None:
    """Crea l'amministratore iniziale solo se non esiste alcun utente."""
    if db.scalar(select(func.count(User.id))) or 0:
        return None

    member = FamilyMember(
        first_name=settings.first_admin_name.split(" ")[0] or "Admin",
        last_name=" ".join(settings.first_admin_name.split(" ")[1:]) or "Famiglia",
        family_role=FamilyRole.ADULT,
        email=settings.first_admin_email,
    )
    db.add(member)
    db.flush()

    user = User(
        email=settings.first_admin_email.lower().strip(),
        full_name=settings.first_admin_name,
        hashed_password=hash_password(settings.first_admin_password),
        role=UserRole.ADMIN,
        is_active=True,
        family_member_id=member.id,
    )
    db.add(user)
    db.flush()

    db.add(NotificationPreference(user_id=user.id, email_address=user.email))
    db.flush()

    logger.info("amministratore iniziale creato", extra={"email": user.email})
    return user


def seed_demo_data(db: Session) -> None:
    """Dati dimostrativi per valutare l'app. Mai attivare in produzione."""
    if db.scalar(select(func.count(Property.id))) or 0:
        return

    admin_member = db.scalar(select(FamilyMember).order_by(FamilyMember.id).limit(1))

    partner = FamilyMember(
        first_name="Giulia",
        last_name="Rossi",
        family_role=FamilyRole.ADULT,
        birth_date=date(1985, 4, 12),
        avatar_color="#7c3aed",
    )
    child = FamilyMember(
        first_name="Marco",
        last_name="Rossi",
        family_role=FamilyRole.CHILD,
        birth_date=date(2014, 9, 3),
        avatar_color="#0ea5e9",
    )
    db.add_all([partner, child])
    db.flush()

    home = Property(
        name="Casa Modena",
        property_type=PropertyType.PRIMARY,
        street="Via Emilia 42",
        postal_code="41121",
        city="Modena",
        province="MO",
        admin_name="Studio Amministrazioni Bianchi",
        admin_email="info@example.com",
        color="#2563eb",
    )
    seaside = Property(
        name="Casa Mare",
        property_type=PropertyType.SECONDARY,
        street="Viale Adriatico 8",
        postal_code="47838",
        city="Riccione",
        province="RN",
        color="#0d9488",
    )
    db.add_all([home, seaside])
    db.flush()

    if admin_member:
        db.add(PropertyOccupant(property_id=home.id, member_id=admin_member.id, relation="owner"))
    db.add(PropertyOccupant(property_id=home.id, member_id=partner.id, relation="owner"))
    db.add(PropertyOccupant(property_id=seaside.id, member_id=partner.id, relation="owner"))

    today = date.today()
    bills = [
        UtilityBill(
            property_id=home.id,
            utility_type=UtilityType.ELECTRICITY,
            supplier="Enel Energia",
            period_start=today.replace(day=1) - timedelta(days=60),
            period_end=today.replace(day=1) - timedelta(days=31),
            due_date=today + timedelta(days=12),
            amount=Decimal("128.40"),
            consumption=Decimal("285.000"),
            consumption_unit="kWh",
            payment_status=PaymentStatus.UNPAID,
        ),
        UtilityBill(
            property_id=home.id,
            utility_type=UtilityType.GAS,
            supplier="Hera Comm",
            period_start=today.replace(day=1) - timedelta(days=60),
            period_end=today.replace(day=1) - timedelta(days=31),
            due_date=today - timedelta(days=5),
            amount=Decimal("96.10"),
            consumption=Decimal("112.500"),
            consumption_unit="Smc",
            payment_status=PaymentStatus.PAID,
            paid_at=today - timedelta(days=8),
        ),
        UtilityBill(
            property_id=seaside.id,
            utility_type=UtilityType.WATER,
            supplier="Romagna Acque",
            period_start=today.replace(day=1) - timedelta(days=90),
            period_end=today.replace(day=1) - timedelta(days=1),
            due_date=today + timedelta(days=25),
            amount=Decimal("54.90"),
            consumption=Decimal("38.000"),
            consumption_unit="mc",
            payment_status=PaymentStatus.UNPAID,
        ),
    ]
    db.add_all(bills)

    devices = [
        DeviceAsset(
            property_id=home.id,
            name="Caldaia Vaillant",
            room="Bagno",
            brand="Vaillant",
            model="ecoTEC plus",
            category=DeviceCategory.BOILER,
            purchase_date=today - timedelta(days=800),
            purchase_price=Decimal("2100.00"),
            warranty_months=24,
            warranty_expires_at=today + timedelta(days=40),
        ),
        DeviceAsset(
            property_id=home.id,
            name="Lavatrice Bosch",
            room="Lavanderia",
            brand="Bosch",
            model="Serie 6",
            category=DeviceCategory.WASHING_MACHINE,
            purchase_date=today - timedelta(days=300),
            purchase_price=Decimal("649.00"),
            warranty_months=24,
            warranty_expires_at=today + timedelta(days=430),
        ),
        DeviceAsset(
            property_id=seaside.id,
            name="Climatizzatore Daikin",
            room="Soggiorno",
            brand="Daikin",
            category=DeviceCategory.AIR_CONDITIONER,
            is_smart=True,
            purchase_date=today - timedelta(days=120),
            purchase_price=Decimal("980.00"),
            warranty_months=36,
            warranty_expires_at=today + timedelta(days=975),
        ),
    ]
    db.add_all(devices)
    db.flush()

    for bill in bills:
        deadline_service.sync_utility_bill(db, bill)
    for device in devices:
        deadline_service.sync_device(db, device)

    if admin_member:
        tax_year = TaxYear(member_id=admin_member.id, year=today.year)
        db.add(tax_year)
        db.flush()
        deadline_service.sync_tax_year(db, tax_year)

    db.flush()
    logger.info("dati dimostrativi creati")


def run() -> None:
    settings.ensure_data_dirs()
    with session_scope() as db:
        tax_categories = seed_tax_categories(db)
        tree_nodes = category_service.seed_default_tree(db)
        tags = seed_tags(db)
        admin = create_first_admin(db)
        if settings.seed_demo_data:
            seed_demo_data(db)

    logger.info(
        "bootstrap completato",
        extra={
            "tax_categories": tax_categories,
            "categories": tree_nodes,
            "tags": tags,
            "admin_created": admin is not None,
        },
    )
    for warning in settings.security_warnings():
        logger.warning("configurazione: %s", warning)


if __name__ == "__main__":
    configure_logging()
    run()
