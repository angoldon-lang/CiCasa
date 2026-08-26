"""Backup del database e verifica d'integrita' dei documenti."""

from __future__ import annotations

import hashlib
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import master_key_fingerprint, sha256_file
from app.core.logging import get_logger
from app.models.document import FileBlob
from app.services import storage

logger = get_logger(__name__)


class BackupError(RuntimeError):
    """Il backup non e' stato prodotto."""


def dump_database() -> Path:
    """Dump logico di PostgreSQL con `pg_dump` in formato custom.

    Il dump logico e' indispensabile: il backup grezzo del volume non
    garantisce la coerenza del cluster se preso a database attivo.
    """
    if settings.is_sqlite:
        raise BackupError("Il dump automatico e' disponibile solo su PostgreSQL.")

    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    destination = settings.backups_dir / f"cicasa-{stamp}.dump"

    environment = os.environ.copy()
    environment["PGPASSWORD"] = settings.postgres_password

    command = [
        "pg_dump",
        "-h",
        settings.postgres_host,
        "-p",
        str(settings.postgres_port),
        "-U",
        settings.postgres_user,
        "-d",
        settings.postgres_db,
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "-f",
        str(destination),
    ]
    try:
        result = subprocess.run(
            command, env=environment, capture_output=True, text=True, timeout=1800, check=False
        )
    except FileNotFoundError as exc:
        raise BackupError(
            "`pg_dump` non disponibile nell'immagine: installare postgresql-client."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise BackupError("Timeout durante il dump del database.") from exc

    if result.returncode != 0:
        destination.unlink(missing_ok=True)
        raise BackupError(f"pg_dump uscito con codice {result.returncode}: {result.stderr[:500]}")

    # Il file di dump contiene tutti i metadati: accesso riservato al proprietario.
    destination.chmod(0o600)
    checksum = sha256_file(destination)
    (destination.with_suffix(".dump.sha256")).write_text(
        f"{checksum}  {destination.name}\n", encoding="utf-8"
    )
    logger.info(
        "dump database completato",
        extra={"file": destination.name, "bytes": destination.stat().st_size},
    )
    return destination


def purge_old_backups() -> int:
    """Rotazione dei dump oltre la retention configurata."""
    retention = settings.backup_retention_days
    if retention <= 0 or not settings.backups_dir.exists():
        return 0
    cutoff = datetime.now(UTC) - timedelta(days=retention)
    removed = 0
    for path in settings.backups_dir.glob("cicasa-*.dump*"):
        try:
            modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
            if modified < cutoff:
                path.unlink()
                removed += 1
        except OSError as exc:  # pragma: no cover - dipende dal file system
            logger.warning("backup non eliminabile: %s", exc)
    return removed


def verify_integrity(db: Session, deep: bool = False) -> dict:
    """Confronta i metadati con i file su disco.

    `deep=False` (predefinito) verifica solo la presenza dei file: e' rapido
    anche con molti documenti.  `deep=True` ricalcola l'hash SHA-256 di ogni
    file in chiaro: piu' affidabile ma pesante su NAS entry-level.
    """
    blobs = list(db.scalars(select(FileBlob)).all())
    missing: list[dict] = []
    corrupted: list[dict] = []
    checked = 0

    for blob in blobs:
        if not storage.file_exists(blob.relative_path):
            missing.append({"blob_id": blob.id, "uid": blob.uid, "path": blob.relative_path})
            continue
        checked += 1
        if not deep:
            continue
        try:
            content = storage.read_bytes(
                blob.relative_path, blob.is_encrypted, blob.wrapped_key, blob.nonce
            )
            if hashlib.sha256(content).hexdigest() != blob.sha256:
                corrupted.append({"blob_id": blob.id, "uid": blob.uid, "path": blob.relative_path})
        except Exception as exc:
            corrupted.append(
                {
                    "blob_id": blob.id,
                    "uid": blob.uid,
                    "path": blob.relative_path,
                    "error": str(exc)[:200],
                }
            )

    report = {
        "checked_at": datetime.now(UTC),
        "total_blobs": len(blobs),
        "files_present": checked,
        "missing_files": missing,
        "corrupted_files": corrupted,
        "deep": deep,
        "healthy": not missing and not corrupted,
        # Serve a diagnosticare i restore: se l'impronta cambia, la chiave
        # master non e' quella con cui i documenti erano stati cifrati.
        "master_key_fingerprint": master_key_fingerprint(),
    }
    logger.info(
        "verifica integrita' completata",
        extra={
            "total": report["total_blobs"],
            "missing": len(missing),
            "corrupted": len(corrupted),
        },
    )
    return report


def list_backups() -> list[dict]:
    if not settings.backups_dir.exists():
        return []
    entries = []
    for path in sorted(settings.backups_dir.glob("cicasa-*.dump"), reverse=True):
        stat = path.stat()
        entries.append(
            {
                "filename": path.name,
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC),
            }
        )
    return entries


def storage_report(db: Session) -> dict:
    usage = storage.storage_usage()
    return {
        **usage,
        "total": sum(usage.values()),
        "free_disk": storage.disk_free_bytes(),
        "blobs_count": int(db.scalar(select(func.count(FileBlob.id))) or 0),
    }
