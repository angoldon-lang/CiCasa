"""Schemi del modulo Famiglia."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import FamilyRole
from app.schemas.common import ORMModel

# Il codice fiscale italiano e' lungo 16 caratteri alfanumerici.
_TAX_CODE_LENGTH = 16


class FamilyMemberBase(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    birth_date: date | None = None
    family_role: FamilyRole = FamilyRole.ADULT
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    avatar_color: str | None = Field(default=None, max_length=16)
    notes: str | None = None
    is_active: bool = True


class FamilyMemberCreate(FamilyMemberBase):
    # Dato sensibile: viene cifrato prima di essere scritto nel database.
    tax_code: str | None = Field(default=None, max_length=16)

    @field_validator("tax_code")
    @classmethod
    def _validate_tax_code(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().upper().replace(" ", "")
        if len(cleaned) != _TAX_CODE_LENGTH or not cleaned.isalnum():
            raise ValueError("Il codice fiscale deve avere 16 caratteri alfanumerici.")
        return cleaned


class FamilyMemberUpdate(BaseModel):
    first_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, max_length=80)
    birth_date: date | None = None
    family_role: FamilyRole | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    avatar_color: str | None = Field(default=None, max_length=16)
    notes: str | None = None
    is_active: bool | None = None
    tax_code: str | None = Field(default=None, max_length=16)


class FamilyMemberRead(ORMModel):
    id: int
    first_name: str
    last_name: str
    display_name: str
    birth_date: date | None
    family_role: FamilyRole
    email: str | None
    phone: str | None
    avatar_color: str | None
    notes: str | None
    is_active: bool
    # Solo le ultime 4 cifre: il codice completo richiede un accesso esplicito.
    tax_code_hint: str | None
    has_account: bool = False
    created_at: datetime


class FamilyMemberDetail(FamilyMemberRead):
    document_count: int = 0
    open_deadlines: int = 0
    tax_years: list[int] = Field(default_factory=list)


class TaxCodeReveal(BaseModel):
    """Risposta all'accesso esplicito al codice fiscale in chiaro (tracciato)."""

    member_id: int
    tax_code: str
