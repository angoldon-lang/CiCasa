"""Astrazione dello storage documentale su file system.

Regole:
  * i percorsi salvati nel database sono SEMPRE relativi a `DOCUMENTS_DIR`,
    cosi' che spostare i dati da Mac a NAS non richieda migrazioni;
  * i file sensibili sono cifrati prima della scrittura (envelope encryption);
  * l'hash SHA-256 salvato si riferisce al contenuto in chiaro.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import shutil
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.config import settings
from app.core.crypto import decrypt_bytes, encrypt_bytes
from app.core.logging import get_logger
from app.models.enums import DataClass

logger = get_logger(__name__)

# Tipi accettati in upload: documenti d'ufficio e foto da smartphone.
ALLOWED_MIME_TYPES: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/webp": ".webp",
    "image/tiff": ".tiff",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "text/plain": ".txt",
    "text/csv": ".csv",
    "message/rfc822": ".eml",
    "application/zip": ".zip",
}

# Classi di dato che vengono sempre cifrate quando la cifratura e' attiva.
ENCRYPTED_DATA_CLASSES = {DataClass.PERSONAL, DataClass.FINANCIAL, DataClass.HEALTH}

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


class StorageError(RuntimeError):
    """Errore non recuperabile durante scrittura o lettura di un file."""


@dataclass(frozen=True)
class StoredFile:
    uid: str
    relative_path: str
    original_filename: str
    mime_type: str
    sha256: str
    size_bytes: int
    is_encrypted: bool
    wrapped_key: str | None
    nonce: str | None


def sanitize_filename(filename: str, fallback: str = "documento") -> str:
    """Rende sicuro un nome file mantenendolo leggibile.

    Rimuove percorsi, normalizza gli accenti e limita la lunghezza, cosi' che
    lo stesso nome sia valido su APFS (macOS), ext4 (NAS) e dentro uno ZIP.
    """
    name = Path(filename or "").name
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    name = _UNSAFE_CHARS.sub("_", name).strip("._-")
    if not name:
        name = fallback
    stem, dot, suffix = name.rpartition(".")
    if not dot:
        return name[:120]
    return f"{stem[:100]}.{suffix[:12]}"


def guess_mime_type(filename: str, declared: str | None = None) -> str:
    """Deduce il MIME type, preferendo quello dichiarato se e' fra i consentiti."""
    if declared and declared.split(";")[0].strip().lower() in ALLOWED_MIME_TYPES:
        return declared.split(";")[0].strip().lower()
    guessed, _ = mimetypes.guess_type(filename)
    return (guessed or declared or "application/octet-stream").split(";")[0].strip().lower()


def is_allowed_mime(mime_type: str) -> bool:
    return mime_type in ALLOWED_MIME_TYPES


def should_encrypt(data_class: str | DataClass) -> bool:
    if not settings.encrypt_documents_at_rest:
        return False
    return str(data_class) in {str(dc) for dc in ENCRYPTED_DATA_CLASSES}


def _target_relative_path(uid: str, filename: str, when: date | None = None) -> str:
    """Organizza i file per anno/mese: cartelle piccole e backup incrementali."""
    when = when or date.today()
    return f"{when.year:04d}/{when.month:02d}/{uid}_{filename}"


def absolute_path(relative_path: str) -> Path:
    """Risolve un percorso relativo dentro `DOCUMENTS_DIR`, bloccando i path traversal."""
    root = settings.documents_dir.resolve()
    candidate = (root / relative_path).resolve()
    if not candidate.is_relative_to(root):
        raise StorageError(f"Percorso fuori dalla radice documenti: {relative_path!r}")
    return candidate


def save_bytes(
    content: bytes,
    original_filename: str,
    mime_type: str,
    data_class: str | DataClass = DataClass.PERSONAL,
    document_date: date | None = None,
) -> StoredFile:
    """Scrive un file su disco, cifrandolo se la classe di dato lo richiede."""
    uid = uuid.uuid4().hex
    safe_name = sanitize_filename(original_filename)
    relative_path = _target_relative_path(uid, safe_name, document_date)
    destination = absolute_path(relative_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    encrypt = should_encrypt(data_class)
    if encrypt:
        payload = encrypt_bytes(content)
        blob, wrapped_key, nonce = payload.ciphertext, payload.wrapped_key, payload.nonce
        sha256, size = payload.sha256, payload.size
    else:
        blob, wrapped_key, nonce = content, None, None
        sha256, size = hashlib.sha256(content).hexdigest(), len(content)

    # Scrittura atomica: file temporaneo + rename, per non lasciare file parziali
    # se il processo viene interrotto durante un upload di grandi dimensioni.
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        temporary.write_bytes(blob)
        temporary.replace(destination)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise StorageError(f"Scrittura del documento non riuscita: {exc}") from exc

    logger.info(
        "documento salvato",
        extra={"uid": uid, "encrypted": encrypt, "size": size, "mime": mime_type},
    )
    return StoredFile(
        uid=uid,
        relative_path=relative_path,
        original_filename=safe_name,
        mime_type=mime_type,
        sha256=sha256,
        size_bytes=size,
        is_encrypted=encrypt,
        wrapped_key=wrapped_key,
        nonce=nonce,
    )


def read_bytes(
    relative_path: str,
    is_encrypted: bool = False,
    wrapped_key: str | None = None,
    nonce: str | None = None,
) -> bytes:
    """Legge un file, decifrandolo se necessario."""
    path = absolute_path(relative_path)
    if not path.exists():
        raise StorageError(f"File non trovato nello storage: {relative_path!r}")
    raw = path.read_bytes()
    if not is_encrypted:
        return raw
    if not wrapped_key or not nonce:
        raise StorageError(
            "File marcato come cifrato ma privo di chiave o nonce: metadati incoerenti."
        )
    return decrypt_bytes(raw, wrapped_key, nonce)


def delete_file(relative_path: str) -> bool:
    try:
        path = absolute_path(relative_path)
    except StorageError:
        return False
    if not path.exists():
        return False
    path.unlink()
    # Rimuove le cartelle anno/mese rimaste vuote.
    for parent in (path.parent, path.parent.parent):
        try:
            if parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError:
            break
    return True


def file_exists(relative_path: str) -> bool:
    try:
        return absolute_path(relative_path).exists()
    except StorageError:
        return False


def storage_usage() -> dict[str, int]:
    """Spazio occupato dalle directory dati, per la dashboard di sistema."""

    def _size(directory: Path) -> int:
        if not directory.exists():
            return 0
        return sum(f.stat().st_size for f in directory.rglob("*") if f.is_file())

    return {
        "documents": _size(settings.documents_dir),
        "previews": _size(settings.previews_dir),
        "exports": _size(settings.exports_dir),
        "backups": _size(settings.backups_dir),
    }


def disk_free_bytes() -> int:
    try:
        return shutil.disk_usage(settings.documents_dir).free
    except OSError:  # pragma: no cover - dipende dal file system
        return 0
