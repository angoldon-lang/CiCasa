"""Password hashing (Argon2id), token di sessione (JWT) e PIN rapido."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from argon2.low_level import Type

from app.core.config import settings

# Parametri Argon2id: prudenti per NAS domestici (64 MiB, 3 passate).
_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=64 * 1024,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

TokenType = Literal["access", "refresh", "pin_challenge"]


# --------------------------------------------------------------------- password
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        _hasher.verify(hashed, password)
        return True
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def password_needs_rehash(hashed: str) -> bool:
    try:
        return _hasher.check_needs_rehash(hashed)
    except (InvalidHashError, ValueError):
        return True


def password_strength_errors(password: str) -> list[str]:
    """Regole minime di robustezza, applicate su registrazione e cambio password."""
    errors: list[str] = []
    if len(password) < 10:
        errors.append("La password deve avere almeno 10 caratteri.")
    if not any(c.isalpha() for c in password):
        errors.append("La password deve contenere almeno una lettera.")
    if not any(c.isdigit() for c in password):
        errors.append("La password deve contenere almeno un numero.")
    return errors


# -------------------------------------------------------------------------- PIN
def hash_pin(pin: str) -> str:
    return _hasher.hash(f"pin:{pin}")


def verify_pin(pin: str, hashed: str) -> bool:
    return verify_password(f"pin:{pin}", hashed)


# ------------------------------------------------------------------------ token
def _now() -> datetime:
    return datetime.now(UTC)


def create_token(
    subject: str | int,
    token_type: TokenType = "access",
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    if expires_delta is None:
        expires_delta = (
            timedelta(days=settings.refresh_token_expire_days)
            if token_type == "refresh"
            else timedelta(minutes=settings.access_token_expire_minutes)
        )
    issued_at = _now()
    payload: dict[str, Any] = {
        "sub": str(subject),
        "typ": token_type,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + expires_delta,
        "jti": secrets.token_urlsafe(16),
        "iss": settings.app_name,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_token(token: str, expected_type: TokenType | None = None) -> dict[str, Any]:
    """Decodifica e valida un token. Solleva `jwt.PyJWTError` se non valido."""
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=["HS256"],
        issuer=settings.app_name,
        options={"require": ["exp", "sub", "typ"]},
    )
    if expected_type is not None and payload.get("typ") != expected_type:
        raise jwt.InvalidTokenError(
            f"Tipo di token inatteso: {payload.get('typ')!r} invece di {expected_type!r}"
        )
    return payload


# ----------------------------------------------------------------------- varie
def generate_recovery_code() -> str:
    """Codice di recupero leggibile, in gruppi di 5 caratteri."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # niente caratteri ambigui
    raw = "".join(secrets.choice(alphabet) for _ in range(20))
    return "-".join(raw[i : i + 5] for i in range(0, 20, 5))


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").upper().encode()).hexdigest()


def verify_recovery_code(code: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_recovery_code(code), hashed)


def constant_time_compare(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)
