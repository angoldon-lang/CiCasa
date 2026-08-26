"""Configurazione applicativa, interamente pilotata da variabili d'ambiente.

Nessun percorso assoluto e' scritto nel codice: la portabilita' Mac -> NAS
dipende esclusivamente dai valori presenti nel file `.env`.
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Identita' applicativa ---------------------------------------------
    app_name: str = "CiCasa"
    app_version: str = "1.0.0"
    role: Literal["api", "worker"] = "api"
    tz: str = "Europe/Rome"
    environment: Literal["development", "production"] = "production"

    app_base_url: str = "https://localhost:8443"
    app_hostname: str = "localhost"

    # --- Database -----------------------------------------------------------
    database_url: str = "postgresql+psycopg://cicasa:cicasa@db:5432/cicasa"
    postgres_user: str = "cicasa"
    postgres_password: str = "cicasa"
    postgres_db: str = "cicasa"
    postgres_host: str = "db"
    postgres_port: int = 5432
    db_echo: bool = False

    # --- Sicurezza ----------------------------------------------------------
    secret_key: str = "insecure-development-secret-change-me"
    master_encryption_key: str = ""
    encrypt_documents_at_rest: bool = True
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    cookie_secure: bool = True
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    max_failed_logins: int = 8
    lockout_minutes: int = 15

    # --- Bootstrap ----------------------------------------------------------
    first_admin_email: str = "admin@example.com"
    first_admin_password: str = "change-me-admin-password"
    first_admin_name: str = "Amministratore"
    seed_demo_data: bool = False

    # --- Storage ------------------------------------------------------------
    documents_dir: Path = Path("/data/documents")
    previews_dir: Path = Path("/data/previews")
    exports_dir: Path = Path("/data/exports")
    backups_dir: Path = Path("/data/backups")
    logs_dir: Path = Path("/data/logs")
    max_upload_mb: int = 50

    # --- Job / scheduler ----------------------------------------------------
    enable_scheduler: bool = False
    reminder_job_time: str = "07:30"
    backup_job_time: str = "03:15"
    export_retention_days: int = 14
    backup_retention_days: int = 30
    log_retention_days: int = 30

    enable_previews: bool = True
    enable_ocr: bool = False
    ocr_languages: str = "ita+eng"

    # --- Notifiche ----------------------------------------------------------
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "cicasa@example.com"
    smtp_starttls: bool = True

    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_default_chat_id: str = ""

    # --- Home Assistant -----------------------------------------------------
    home_assistant_enabled: bool = False
    home_assistant_base_url: str = ""
    home_assistant_token: str = ""

    # --- Logging ------------------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = True

    # ------------------------------------------------------------------ utils
    @field_validator("reminder_job_time", "backup_job_time")
    @classmethod
    def _validate_hhmm(cls, value: str) -> str:
        try:
            hour, minute = value.split(":")
            if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
                raise ValueError
        except (ValueError, AttributeError) as exc:  # pragma: no cover - config
            raise ValueError(f"Orario non valido (atteso HH:MM): {value!r}") from exc
        return value

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def webauthn_rp_id(self) -> str:
        """Relying Party ID per WebAuthn: l'hostname senza porta ne' schema."""
        host = self.app_base_url.split("://")[-1].split("/")[0]
        return host.split(":")[0] or "localhost"

    @property
    def webauthn_origin(self) -> str:
        return self.app_base_url.rstrip("/")

    @property
    def data_dirs(self) -> tuple[Path, ...]:
        return (
            self.documents_dir,
            self.previews_dir,
            self.exports_dir,
            self.backups_dir,
            self.logs_dir,
        )

    def ensure_data_dirs(self) -> None:
        for directory in self.data_dirs:
            directory.mkdir(parents=True, exist_ok=True)

    def security_warnings(self) -> list[str]:
        """Problemi di configurazione da segnalare all'amministratore."""
        warnings: list[str] = []
        if "change-me" in self.secret_key or "insecure" in self.secret_key:
            warnings.append(
                "SECRET_KEY non e' stata personalizzata: le sessioni sono falsificabili."
            )
        if self.encrypt_documents_at_rest and (
            not self.master_encryption_key or "change-me" in self.master_encryption_key
        ):
            warnings.append(
                "MASTER_ENCRYPTION_KEY non impostata: la cifratura dei documenti "
                "usa una chiave derivata da SECRET_KEY, non adeguata in produzione."
            )
        if "change-me" in self.first_admin_password:
            warnings.append("FIRST_ADMIN_PASSWORD e' ancora quella di esempio: cambiarla subito.")
        if not self.cookie_secure:
            warnings.append("COOKIE_SECURE=false: i cookie di sessione viaggiano anche in HTTP.")
        return warnings


@functools.lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
