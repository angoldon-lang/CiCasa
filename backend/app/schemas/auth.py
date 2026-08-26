"""Schemi di autenticazione, sessione e profilo utente."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import password_strength_errors
from app.models.enums import UserRole
from app.schemas.common import ORMModel


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    totp_code: str | None = Field(default=None, max_length=10)
    # Sessione estesa su dispositivo personale ("ricordami").
    remember_me: bool = False


class PinLoginRequest(BaseModel):
    pin: str = Field(min_length=4, max_length=12)


class SetPinRequest(BaseModel):
    pin: str = Field(min_length=4, max_length=12)
    current_password: str

    @field_validator("pin")
    @classmethod
    def _numeric_pin(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("Il PIN deve contenere solo cifre.")
        if len(set(value)) == 1:
            raise ValueError("Il PIN non puo' essere composto da una sola cifra ripetuta.")
        return value


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong_enough(cls, value: str) -> str:
        errors = password_strength_errors(value)
        if errors:
            raise ValueError(" ".join(errors))
        return value


class TotpSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str
    detail: str = "Inquadrare il QR con l'app di autenticazione, poi confermare con un codice."


class TotpConfirmRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    role: UserRole = UserRole.ADULT
    is_active: bool = True
    family_member_id: int | None = None


class UserCreate(UserBase):
    password: str

    @field_validator("password")
    @classmethod
    def _strong_enough(cls, value: str) -> str:
        errors = password_strength_errors(value)
        if errors:
            raise ValueError(" ".join(errors))
        return value


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=150)
    role: UserRole | None = None
    is_active: bool | None = None
    family_member_id: int | None = None


class UserRead(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    family_member_id: int | None
    totp_enabled: bool
    last_login_at: datetime | None
    created_at: datetime


class SessionInfo(BaseModel):
    """Contesto restituito dopo il login e da `/auth/me`."""

    model_config = ConfigDict(from_attributes=True)

    user: UserRead
    permissions: list[str]
    data_classes: list[str]
    has_pin: bool
    unread_notifications: int = 0
    expires_at: datetime


class AccessGrantCreate(BaseModel):
    user_id: int
    scope_type: str = Field(pattern="^(property|member|category|tax)$")
    scope_id: int | None = None
    permissions: list[str]


class AccessGrantRead(ORMModel):
    id: int
    user_id: int
    scope_type: str
    scope_id: int | None
    permissions: list[str]


class WebAuthnRegisterStart(BaseModel):
    device_label: str = Field(default="Dispositivo", max_length=80)


class WebAuthnRegisterFinish(BaseModel):
    device_label: str = Field(default="Dispositivo", max_length=80)
    credential: dict


class WebAuthnLoginStart(BaseModel):
    email: EmailStr | None = None


class WebAuthnLoginFinish(BaseModel):
    credential: dict


class WebAuthnCredentialRead(ORMModel):
    id: int
    device_label: str
    created_at: datetime
    last_used_at: datetime | None


class RecoveryCodeResponse(BaseModel):
    recovery_code: str
    detail: str = (
        "Conservare questo codice offline: e' l'unico modo per rientrare se si "
        "perdono password e secondo fattore. Non verra' mostrato di nuovo."
    )
