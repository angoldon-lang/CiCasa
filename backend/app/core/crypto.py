"""Cifratura applicativa dei documenti (envelope encryption).

Modello:
  * ogni file ha una DEK (Data Encryption Key) casuale da 32 byte;
  * il contenuto e' cifrato con AES-256-GCM usando la DEK e un nonce da 12 byte;
  * la DEK e' a sua volta cifrata ("wrapped") con la KEK master applicativa,
    derivata via HKDF-SHA256 da `MASTER_ENCRYPTION_KEY`;
  * nel database si salvano soltanto DEK cifrata, nonce e hash SHA-256 del
    testo in chiaro (per verifica di integrita' e rilevamento duplicati).

Conseguenza operativa: perdere `MASTER_ENCRYPTION_KEY` rende i documenti
cifrati irrecuperabili.  Vedi `docs/sicurezza.md` per la procedura di recovery.
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

NONCE_SIZE = 12
KEY_SIZE = 32
_HKDF_INFO = b"cicasa/document-encryption/v1"
_READ_CHUNK = 1024 * 1024


class DecryptionError(RuntimeError):
    """La chiave master non corrisponde o il file cifrato e' corrotto."""


@dataclass(frozen=True)
class EncryptedPayload:
    ciphertext: bytes
    wrapped_key: str  # base64 di (nonce || DEK cifrata)
    nonce: str  # base64 del nonce del contenuto
    sha256: str  # hash del testo in chiaro
    size: int  # dimensione del testo in chiaro


def _master_key() -> bytes:
    """Deriva la KEK a 32 byte dal segreto configurato."""
    raw = settings.master_encryption_key or settings.secret_key
    if not raw:
        raise RuntimeError(
            "Nessun segreto disponibile per la cifratura: impostare "
            "MASTER_ENCRYPTION_KEY nel file .env."
        )
    # Se il valore e' esadecimale a 64 caratteri lo usiamo come materiale grezzo.
    try:
        material = bytes.fromhex(raw) if len(raw) == 64 else raw.encode("utf-8")
    except ValueError:
        material = raw.encode("utf-8")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=None,
        info=_HKDF_INFO,
    ).derive(material)


def master_key_fingerprint() -> str:
    """Impronta pubblica della chiave master, per diagnosticare i restore."""
    return hashlib.sha256(_master_key()).hexdigest()[:16]


def _wrap_dek(dek: bytes) -> str:
    nonce = os.urandom(NONCE_SIZE)
    wrapped = AESGCM(_master_key()).encrypt(nonce, dek, _HKDF_INFO)
    return base64.b64encode(nonce + wrapped).decode("ascii")


def _unwrap_dek(wrapped_key: str) -> bytes:
    blob = base64.b64decode(wrapped_key)
    nonce, wrapped = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    try:
        return AESGCM(_master_key()).decrypt(nonce, wrapped, _HKDF_INFO)
    except InvalidTag as exc:
        raise DecryptionError(
            "Impossibile decifrare la chiave del documento: la "
            "MASTER_ENCRYPTION_KEY non corrisponde a quella usata in scrittura."
        ) from exc


def encrypt_bytes(plaintext: bytes) -> EncryptedPayload:
    dek = os.urandom(KEY_SIZE)
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(dek).encrypt(nonce, plaintext, None)
    return EncryptedPayload(
        ciphertext=ciphertext,
        wrapped_key=_wrap_dek(dek),
        nonce=base64.b64encode(nonce).decode("ascii"),
        sha256=hashlib.sha256(plaintext).hexdigest(),
        size=len(plaintext),
    )


def decrypt_bytes(ciphertext: bytes, wrapped_key: str, nonce: str) -> bytes:
    dek = _unwrap_dek(wrapped_key)
    try:
        return AESGCM(dek).decrypt(base64.b64decode(nonce), ciphertext, None)
    except InvalidTag as exc:
        raise DecryptionError(
            "Contenuto del documento non decifrabile: file corrotto o alterato."
        ) from exc


def sha256_stream(stream: BinaryIO) -> tuple[str, int]:
    """Hash e dimensione di uno stream, senza caricarlo tutto in memoria."""
    digest = hashlib.sha256()
    size = 0
    for chunk in iter(lambda: stream.read(_READ_CHUNK), b""):
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_READ_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ------------------------------------------------- campi brevi (es. codice fiscale)
_FIELD_INFO = b"cicasa/field-encryption/v1"


def _field_key() -> bytes:
    """Chiave dedicata ai campi del database, distinta da quella dei documenti."""
    raw = settings.master_encryption_key or settings.secret_key
    try:
        material = bytes.fromhex(raw) if len(raw) == 64 else raw.encode("utf-8")
    except ValueError:
        material = raw.encode("utf-8")
    return HKDF(algorithm=hashes.SHA256(), length=KEY_SIZE, salt=None, info=_FIELD_INFO).derive(
        material
    )


def encrypt_text(plaintext: str) -> str:
    """Cifra un campo breve. Restituisce base64 di (nonce || ciphertext)."""
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(_field_key()).encrypt(nonce, plaintext.encode("utf-8"), _FIELD_INFO)
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def decrypt_text(token: str) -> str:
    blob = base64.b64decode(token)
    nonce, ciphertext = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    try:
        return AESGCM(_field_key()).decrypt(nonce, ciphertext, _FIELD_INFO).decode("utf-8")
    except InvalidTag as exc:
        raise DecryptionError(
            "Campo cifrato non leggibile: la chiave master non corrisponde."
        ) from exc
