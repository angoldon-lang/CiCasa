"""Utenti applicativi, credenziali e permessi granulari."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IdMixin, TimestampMixin
from app.models.enums import DataClass, FamilyRole, Permission, UserRole

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.tax import TaxYear


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.ADULT)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # PIN rapido per riapertura sessione su dispositivo fidato.
    hashed_pin: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # 2FA TOTP (opzionale, consigliato per gli amministratori).
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Codice di recupero monouso, salvato solo come hash.
    recovery_code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Protezione da forza bruta.
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Invalida tutte le sessioni emesse prima di questo istante.
    sessions_valid_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Preferenze interfaccia (tema, densita', filtri predefiniti).
    preferences: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    family_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("family_members.id", ondelete="SET NULL"), nullable=True, index=True
    )

    family_member: Mapped[FamilyMember | None] = relationship(
        back_populates="user", foreign_keys=[family_member_id]
    )
    credentials: Mapped[list[WebAuthnCredential]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    grants: Mapped[list[AccessGrant]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    notification_preference: Mapped[NotificationPreference | None] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )

    # ------------------------------------------------------------------ helpers
    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    def base_permissions(self) -> set[Permission]:
        """Permessi impliciti derivanti dal ruolo."""
        if self.role == UserRole.ADMIN:
            return set(Permission)
        if self.role == UserRole.ADULT:
            return {Permission.READ, Permission.UPLOAD, Permission.EDIT, Permission.EXPORT}
        if self.role == UserRole.TECH_GUEST:
            return {Permission.READ}
        return {Permission.READ}

    def allowed_data_classes(self) -> set[DataClass]:
        """Classi di dato consultabili in base al ruolo."""
        if self.role in (UserRole.ADMIN, UserRole.ADULT):
            return set(DataClass)
        if self.role == UserRole.READER:
            return {DataClass.PUBLIC_HOME, DataClass.PERSONAL}
        # Minori e ospiti tecnici non accedono a dati sensibili.
        return {DataClass.PUBLIC_HOME}


class FamilyMember(IdMixin, TimestampMixin, Base):
    """Persona gestita dall'applicazione (puo' non avere un account)."""

    __tablename__ = "family_members"

    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Codice fiscale: dato personale, cifrato a riposo nel database.
    tax_code_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Ultime 4 cifre in chiaro, per riconoscere il record senza decifrare.
    tax_code_hint: Mapped[str | None] = mapped_column(String(8), nullable=True)

    family_role: Mapped[str] = mapped_column(String(20), nullable=False, default=FamilyRole.ADULT)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    avatar_color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped[User | None] = relationship(
        back_populates="family_member",
        foreign_keys="User.family_member_id",
        uselist=False,
    )
    documents: Mapped[list[Document]] = relationship(back_populates="owner_member")
    tax_years: Mapped[list[TaxYear]] = relationship(
        back_populates="member", cascade="all, delete-orphan"
    )

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class WebAuthnCredential(IdMixin, TimestampMixin, Base):
    """Passkey registrata (Face ID / Touch ID su iOS via Safari)."""

    __tablename__ = "webauthn_credentials"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    credential_id: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    sign_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transports: Mapped[str | None] = mapped_column(String(120), nullable=True)
    device_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Dispositivo")
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="credentials")


class AccessGrant(IdMixin, TimestampMixin, Base):
    """Permesso granulare su casa, familiare o categoria documentale.

    `scope_type` vale 'property', 'member', 'category' o 'tax';
    `scope_id` e' l'identificativo dell'oggetto (NULL = tutti gli oggetti
    di quel tipo).  `permissions` e' una lista di valori `Permission`.
    """

    __tablename__ = "access_grants"
    __table_args__ = (UniqueConstraint("user_id", "scope_type", "scope_id", name="uq_grant_scope"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    permissions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    user: Mapped[User] = relationship(back_populates="grants")
