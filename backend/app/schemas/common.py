"""Schemi condivisi: paginazione, esiti, tipi base."""

from __future__ import annotations

from typing import Generic, TypeVar

import email_validator
from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

# ---------------------------------------------------------------- email LAN
# `email-validator` rifiuta per impostazione predefinita i domini a uso
# speciale (`local`, `localhost`, `lan`, `home.arpa`).  In un'installazione
# domestica sono indirizzi legittimi — `papa@casa.lan` identifica un utente
# anche se non e' recapitabile su Internet — quindi vengono ammessi.
# La consegna effettiva resta un problema del server SMTP, non della
# validazione del formato.
_LAN_DOMAINS = ("local", "localhost", "lan", "home", "internal", "arpa", "test")
for _domain in _LAN_DOMAINS:
    if _domain in email_validator.SPECIAL_USE_DOMAIN_NAMES:
        email_validator.SPECIAL_USE_DOMAIN_NAMES.remove(_domain)



class ORMModel(BaseModel):
    """Base per gli schemi che leggono direttamente dagli oggetti ORM."""

    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    detail: str


class OperationResult(BaseModel):
    success: bool = True
    detail: str
    affected: int = 0


class Page(BaseModel, Generic[T]):
    """Risposta paginata standard."""

    items: list[T]
    total: int
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, page: int, page_size: int) -> Page[T]:
        pages = max(1, -(-total // page_size))  # divisione intera arrotondata per eccesso
        return cls(items=items, total=total, page=page, page_size=page_size, pages=pages)


class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=200)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size
