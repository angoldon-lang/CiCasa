"""Autenticazione: password, PIN rapido, TOTP, passkey WebAuthn."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta

import jwt
import pyotp
from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    AdminUser,
    CurrentUser,
    DbSession,
    bad_request,
    not_found,
)
from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import (
    create_token,
    decode_token,
    generate_recovery_code,
    hash_password,
    hash_pin,
    hash_recovery_code,
    password_needs_rehash,
    verify_password,
    verify_pin,
)
from app.models.enums import AuditAction, UserRole
from app.models.user import AccessGrant, User, WebAuthnCredential
from app.schemas.auth import (
    AccessGrantCreate,
    AccessGrantRead,
    ChangePasswordRequest,
    LoginRequest,
    PinLoginRequest,
    RecoveryCodeResponse,
    SessionInfo,
    SetPinRequest,
    TotpConfirmRequest,
    TotpSetupResponse,
    UserCreate,
    UserRead,
    UserUpdate,
    WebAuthnCredentialRead,
    WebAuthnLoginFinish,
    WebAuthnLoginStart,
    WebAuthnRegisterFinish,
    WebAuthnRegisterStart,
)
from app.schemas.common import Message
from app.services import audit, notifications
from app.services.permissions import visible_data_classes

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["Autenticazione"])

# Le sfide WebAuthn vivono pochi minuti e sono monouso: tenerle in memoria
# evita di persistere dati crittografici temporanei nel database.
_WEBAUTHN_CHALLENGES: dict[str, tuple[bytes, datetime]] = {}
_CHALLENGE_TTL = timedelta(minutes=5)


# --------------------------------------------------------------------- cookie
def _set_session_cookies(response: Response, user: User, remember_me: bool = False) -> datetime:
    access_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_token(user.id, "access", access_expires)
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        max_age=int(access_expires.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    if remember_me:
        refresh_expires = timedelta(days=settings.refresh_token_expire_days)
        response.set_cookie(
            REFRESH_COOKIE_NAME,
            create_token(user.id, "refresh", refresh_expires),
            max_age=int(refresh_expires.total_seconds()),
            httponly=True,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            path="/api/auth",
        )
    return datetime.now(UTC) + access_expires


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")


def _session_info(db: DbSession, user: User, expires_at: datetime) -> SessionInfo:
    return SessionInfo(
        user=UserRead.model_validate(user),
        permissions=sorted(str(p) for p in user.base_permissions()),
        data_classes=visible_data_classes(user),
        has_pin=user.hashed_pin is not None,
        unread_notifications=notifications.unread_count(db, user),
        expires_at=expires_at,
    )


def _revocation_timestamp() -> datetime:
    """Istante di revoca delle sessioni, troncato al secondo.

    Il claim `iat` dei JWT ha risoluzione al secondo: senza troncamento un
    token emesso nello stesso istante della revoca risulterebbe "precedente"
    ad essa e verrebbe rifiutato, disconnettendo anche chi ha appena cambiato
    la password.
    """
    return datetime.now(UTC).replace(microsecond=0)


def _is_locked(user: User) -> bool:
    if user.locked_until is None:
        return False
    locked_until = user.locked_until
    if locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=UTC)
    return locked_until > datetime.now(UTC)


def _register_failure(db: DbSession, user: User) -> None:
    """Blocco temporaneo progressivo contro i tentativi a forza bruta."""
    user.failed_login_count += 1
    if user.failed_login_count >= settings.max_failed_logins:
        user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.lockout_minutes)
        user.failed_login_count = 0
    db.commit()


# ---------------------------------------------------------------------- login
@router.post("/login", response_model=SessionInfo, summary="Accesso con email e password")
def login(payload: LoginRequest, request: Request, response: Response, db: DbSession):
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))

    # Messaggio identico in tutti i casi di fallimento: non si rivela se
    # l'indirizzo esiste.
    generic_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenziali non valide.",
    )

    if user is None:
        # Verifica fittizia per non far trapelare l'esistenza dell'utente
        # dalla differenza di tempo di risposta.
        verify_password(payload.password, hash_password("dummy-password-placeholder"))
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            summary="Email inesistente",
            success=False,
            request=request,
            commit=True,
        )
        raise generic_error

    if _is_locked(user):
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            user=user,
            summary="Account bloccato",
            success=False,
            request=request,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Troppi tentativi non riusciti. Riprovare fra {settings.lockout_minutes} minuti."
            ),
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Utente disattivato.")

    if not verify_password(payload.password, user.hashed_password):
        _register_failure(db, user)
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            user=user,
            summary="Password errata",
            success=False,
            request=request,
            commit=True,
        )
        raise generic_error

    if user.totp_enabled:
        if not payload.totp_code:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Codice di verifica a due fattori richiesto.",
                headers={"X-Requires-TOTP": "true"},
            )
        if not pyotp.TOTP(user.totp_secret).verify(payload.totp_code, valid_window=1):
            _register_failure(db, user)
            audit.record(
                db,
                AuditAction.LOGIN_FAILED,
                user=user,
                summary="Codice TOTP errato",
                success=False,
                request=request,
                commit=True,
            )
            raise generic_error

    # Se i parametri Argon2 sono cambiati, si ricalcola l'hash trasparentemente.
    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.now(UTC)

    expires_at = _set_session_cookies(response, user, payload.remember_me)
    audit.record(db, AuditAction.LOGIN, user=user, summary="Accesso riuscito", request=request)
    db.commit()
    return _session_info(db, user, expires_at)


@router.post("/refresh", response_model=SessionInfo, summary="Rinnova la sessione")
def refresh_session(request: Request, response: Response, db: DbSession):
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nessun token di rinnovo presente.",
        )
    try:
        payload = decode_token(token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        _clear_session_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token di rinnovo non valido o scaduto.",
        ) from exc

    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        _clear_session_cookies(response)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Utente non attivo.")

    expires_at = _set_session_cookies(response, user, remember_me=True)
    return _session_info(db, user, expires_at)


@router.post("/pin-login", response_model=SessionInfo, summary="Riapertura sessione con PIN")
def pin_login(payload: PinLoginRequest, request: Request, response: Response, db: DbSession):
    """Secondo fattore locale: richiede un token di rinnovo gia' presente.

    Il PIN da solo non autentica: vale come sblocco rapido su un dispositivo
    che ha gia' completato un accesso con password.
    """
    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Il PIN e' utilizzabile solo su un dispositivo gia' riconosciuto.",
        )
    try:
        claims = decode_token(token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        _clear_session_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Dispositivo non piu' valido."
        ) from exc

    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active or user.hashed_pin is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="PIN non configurato.")
    if _is_locked(user):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Troppi tentativi. Riprovare piu' tardi.",
        )
    if not verify_pin(payload.pin, user.hashed_pin):
        _register_failure(db, user)
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            user=user,
            summary="PIN errato",
            success=False,
            request=request,
            commit=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="PIN non corretto.")

    user.failed_login_count = 0
    user.last_login_at = datetime.now(UTC)
    expires_at = _set_session_cookies(response, user, remember_me=True)
    audit.record(db, AuditAction.LOGIN, user=user, summary="Accesso con PIN", request=request)
    db.commit()
    return _session_info(db, user, expires_at)


@router.post("/logout", response_model=Message, summary="Chiude la sessione")
def logout(request: Request, response: Response, db: DbSession, user: CurrentUser):
    _clear_session_cookies(response)
    audit.record(db, AuditAction.LOGOUT, user=user, summary="Disconnessione", request=request)
    db.commit()
    return Message(detail="Sessione chiusa.")


@router.get("/me", response_model=SessionInfo, summary="Profilo e permessi correnti")
def read_me(db: DbSession, user: CurrentUser):
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    return _session_info(db, user, expires_at)


# ------------------------------------------------------------------ password
@router.post("/change-password", response_model=Message, summary="Cambio password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    db: DbSession,
    user: CurrentUser,
):
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Password attuale non corretta."
        )
    if verify_password(payload.new_password, user.hashed_password):
        raise bad_request("La nuova password deve essere diversa da quella attuale.")

    user.hashed_password = hash_password(payload.new_password)
    # Invalida tutte le sessioni aperte altrove.
    user.sessions_valid_from = _revocation_timestamp()
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="Password modificata",
        request=request,
    )
    db.commit()

    # La sessione corrente viene riemessa, cosi' l'utente non viene espulso.
    _set_session_cookies(response, user, remember_me=False)
    return Message(detail="Password aggiornata. Le altre sessioni sono state chiuse.")


@router.post("/pin", response_model=Message, summary="Imposta il PIN rapido")
def set_pin(payload: SetPinRequest, request: Request, db: DbSession, user: CurrentUser):
    if not verify_password(payload.current_password, user.hashed_password):
        raise bad_request("Password non corretta.")
    user.hashed_pin = hash_pin(payload.pin)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="PIN impostato",
        request=request,
    )
    db.commit()
    return Message(detail="PIN impostato.")


@router.delete("/pin", response_model=Message, summary="Rimuove il PIN rapido")
def delete_pin(request: Request, db: DbSession, user: CurrentUser):
    user.hashed_pin = None
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="PIN rimosso",
        request=request,
    )
    db.commit()
    return Message(detail="PIN rimosso.")


@router.post(
    "/recovery-code", response_model=RecoveryCodeResponse, summary="Genera codice di recupero"
)
def create_recovery_code(request: Request, db: DbSession, user: CurrentUser):
    code = generate_recovery_code()
    user.recovery_code_hash = hash_recovery_code(code)
    audit.record(
        db,
        AuditAction.UPDATE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="Codice di recupero generato",
        request=request,
    )
    db.commit()
    return RecoveryCodeResponse(recovery_code=code)


# ---------------------------------------------------------------------- TOTP
@router.post("/totp/setup", response_model=TotpSetupResponse, summary="Avvia configurazione 2FA")
def setup_totp(db: DbSession, user: CurrentUser):
    if user.totp_enabled:
        raise bad_request("Il secondo fattore e' gia' attivo.")
    secret = pyotp.random_base32()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=settings.app_name)
    return TotpSetupResponse(secret=secret, otpauth_uri=uri)


@router.post("/totp/confirm", response_model=Message, summary="Conferma e attiva 2FA")
def confirm_totp(payload: TotpConfirmRequest, request: Request, db: DbSession, user: CurrentUser):
    if not user.totp_secret:
        raise bad_request("Configurazione del secondo fattore non avviata.")
    if not pyotp.TOTP(user.totp_secret).verify(payload.code, valid_window=1):
        raise bad_request("Codice non valido. Verificare l'orario del dispositivo.")
    user.totp_enabled = True
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="Secondo fattore TOTP attivato",
        request=request,
    )
    db.commit()
    return Message(detail="Secondo fattore attivato.")


@router.delete("/totp", response_model=Message, summary="Disattiva 2FA")
def disable_totp(payload: TotpConfirmRequest, request: Request, db: DbSession, user: CurrentUser):
    if not user.totp_enabled:
        raise bad_request("Il secondo fattore non e' attivo.")
    if not pyotp.TOTP(user.totp_secret).verify(payload.code, valid_window=1):
        raise bad_request("Codice non valido.")
    user.totp_enabled = False
    user.totp_secret = None
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary="Secondo fattore TOTP disattivato",
        request=request,
    )
    db.commit()
    return Message(detail="Secondo fattore disattivato.")


# ------------------------------------------------------------------ WebAuthn
# Le passkey sono la strada corretta per usare Face ID / Touch ID da Safari:
# iOS non espone alcuna API proprietaria per il riconoscimento biometrico alle
# web app, ma il verificatore utente di WebAuthn puo' essere soddisfatto
# proprio con Face ID/Touch ID.
def _prune_challenges() -> None:
    now = datetime.now(UTC)
    for key in [k for k, (_, exp) in _WEBAUTHN_CHALLENGES.items() if exp < now]:
        _WEBAUTHN_CHALLENGES.pop(key, None)


def _store_challenge(key: str, challenge: bytes) -> None:
    _prune_challenges()
    _WEBAUTHN_CHALLENGES[key] = (challenge, datetime.now(UTC) + _CHALLENGE_TTL)


def _take_challenge(key: str) -> bytes:
    _prune_challenges()
    entry = _WEBAUTHN_CHALLENGES.pop(key, None)
    if entry is None:
        raise bad_request("Sfida WebAuthn scaduta o gia' utilizzata. Riprovare.")
    return entry[0]


def _webauthn_modules():
    try:
        import webauthn
        from webauthn.helpers import options_to_json
        from webauthn.helpers.structs import (
            AuthenticatorSelectionCriteria,
            PublicKeyCredentialDescriptor,
            ResidentKeyRequirement,
            UserVerificationRequirement,
        )
    except ImportError as exc:  # pragma: no cover - dipende dall'immagine
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Supporto WebAuthn non disponibile in questa installazione.",
        ) from exc
    return (
        webauthn,
        options_to_json,
        AuthenticatorSelectionCriteria,
        PublicKeyCredentialDescriptor,
        ResidentKeyRequirement,
        UserVerificationRequirement,
    )


@router.post("/webauthn/register/start", summary="Avvia registrazione passkey")
def webauthn_register_start(payload: WebAuthnRegisterStart, db: DbSession, user: CurrentUser):
    (
        webauthn,
        options_to_json,
        AuthenticatorSelectionCriteria,
        PublicKeyCredentialDescriptor,
        ResidentKeyRequirement,
        UserVerificationRequirement,
    ) = _webauthn_modules()

    existing = db.scalars(
        select(WebAuthnCredential).where(WebAuthnCredential.user_id == user.id)
    ).all()

    options = webauthn.generate_registration_options(
        rp_id=settings.webauthn_rp_id,
        rp_name=settings.app_name,
        user_id=str(user.id).encode(),
        user_name=user.email,
        user_display_name=user.full_name,
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64.urlsafe_b64decode(c.credential_id + "=="))
            for c in existing
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            # `preferred` consente a iOS di soddisfare la verifica utente con
            # Face ID o Touch ID senza rendere obbligatorio il biometrico.
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    _store_challenge(f"reg:{user.id}", options.challenge)
    return json.loads(options_to_json(options))


@router.post(
    "/webauthn/register/finish", response_model=Message, summary="Completa registrazione passkey"
)
def webauthn_register_finish(
    payload: WebAuthnRegisterFinish, request: Request, db: DbSession, user: CurrentUser
):
    webauthn = _webauthn_modules()[0]
    challenge = _take_challenge(f"reg:{user.id}")
    try:
        verification = webauthn.verify_registration_response(
            credential=payload.credential,
            expected_challenge=challenge,
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origin,
        )
    except Exception as exc:
        raise bad_request(f"Registrazione della passkey non riuscita: {exc}") from exc

    credential_id = base64.urlsafe_b64encode(verification.credential_id).decode().rstrip("=")
    if db.scalar(
        select(WebAuthnCredential).where(WebAuthnCredential.credential_id == credential_id)
    ):
        raise bad_request("Questa passkey e' gia' registrata.")

    db.add(
        WebAuthnCredential(
            user_id=user.id,
            credential_id=credential_id,
            public_key=base64.b64encode(verification.credential_public_key).decode(),
            sign_count=verification.sign_count,
            device_label=payload.device_label,
        )
    )
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary=f"Passkey registrata: {payload.device_label}",
        request=request,
    )
    db.commit()
    return Message(detail="Passkey registrata.")


@router.post("/webauthn/login/start", summary="Avvia accesso con passkey")
def webauthn_login_start(payload: WebAuthnLoginStart, db: DbSession):
    (
        webauthn,
        options_to_json,
        _,
        PublicKeyCredentialDescriptor,
        _,
        UserVerificationRequirement,
    ) = _webauthn_modules()

    allowed: list = []
    if payload.email:
        user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
        if user:
            allowed = [
                PublicKeyCredentialDescriptor(id=base64.urlsafe_b64decode(c.credential_id + "=="))
                for c in db.scalars(
                    select(WebAuthnCredential).where(WebAuthnCredential.user_id == user.id)
                ).all()
            ]

    options = webauthn.generate_authentication_options(
        rp_id=settings.webauthn_rp_id,
        allow_credentials=allowed,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    # Sfida indicizzata dal suo stesso valore: il flusso di login e' anonimo
    # finche' non si conosce la credenziale usata.
    handle = base64.urlsafe_b64encode(options.challenge).decode().rstrip("=")
    _store_challenge(f"auth:{handle}", options.challenge)
    result = json.loads(options_to_json(options))
    result["challengeHandle"] = handle
    return result


@router.post(
    "/webauthn/login/finish", response_model=SessionInfo, summary="Completa accesso con passkey"
)
def webauthn_login_finish(
    payload: WebAuthnLoginFinish, request: Request, response: Response, db: DbSession
):
    webauthn = _webauthn_modules()[0]
    raw_id = payload.credential.get("rawId") or payload.credential.get("id")
    if not raw_id:
        raise bad_request("Credenziale WebAuthn incompleta.")

    stored = db.scalar(
        select(WebAuthnCredential).where(
            WebAuthnCredential.credential_id == str(raw_id).rstrip("=")
        )
    )
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Passkey non riconosciuta."
        )

    handle = payload.credential.get("challengeHandle") or (
        payload.credential.get("response") or {}
    ).get("challengeHandle")
    if not handle:
        raise bad_request("Riferimento alla sfida WebAuthn mancante.")
    challenge = _take_challenge(f"auth:{handle}")

    try:
        verification = webauthn.verify_authentication_response(
            credential=payload.credential,
            expected_challenge=challenge,
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origin,
            credential_public_key=base64.b64decode(stored.public_key),
            credential_current_sign_count=stored.sign_count,
        )
    except Exception as exc:
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            summary="Verifica passkey non riuscita",
            success=False,
            request=request,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Verifica della passkey non riuscita: {exc}",
        ) from exc

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Utente non attivo.")

    stored.sign_count = verification.new_sign_count
    stored.last_used_at = datetime.now(UTC)
    user.last_login_at = datetime.now(UTC)
    user.failed_login_count = 0

    expires_at = _set_session_cookies(response, user, remember_me=True)
    audit.record(db, AuditAction.LOGIN, user=user, summary="Accesso con passkey", request=request)
    db.commit()
    return _session_info(db, user, expires_at)


@router.get(
    "/webauthn/credentials",
    response_model=list[WebAuthnCredentialRead],
    summary="Passkey registrate",
)
def list_credentials(db: DbSession, user: CurrentUser):
    return db.scalars(
        select(WebAuthnCredential)
        .where(WebAuthnCredential.user_id == user.id)
        .order_by(WebAuthnCredential.created_at.desc())
    ).all()


@router.delete(
    "/webauthn/credentials/{credential_id}", response_model=Message, summary="Rimuove una passkey"
)
def delete_credential(credential_id: int, request: Request, db: DbSession, user: CurrentUser):
    credential = db.get(WebAuthnCredential, credential_id)
    if credential is None or credential.user_id != user.id:
        raise not_found("Passkey")
    label = credential.device_label
    db.delete(credential)
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=user,
        entity_type="user",
        entity_id=user.id,
        summary=f"Passkey rimossa: {label}",
        request=request,
    )
    db.commit()
    return Message(detail="Passkey rimossa.")


# ------------------------------------------------------- gestione utenti (admin)
@router.get("/users", response_model=list[UserRead], summary="Elenco utenti")
def list_users(db: DbSession, admin: AdminUser):
    return db.scalars(select(User).order_by(User.full_name)).all()


@router.post(
    "/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crea un utente",
)
def create_user(payload: UserCreate, request: Request, db: DbSession, admin: AdminUser):
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise bad_request("Esiste gia' un utente con questo indirizzo email.")

    user = User(
        email=email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
        family_member_id=payload.family_member_id,
    )
    db.add(user)
    db.flush()
    notifications.get_or_create_preference(db, user)
    audit.record(
        db,
        AuditAction.CREATE,
        user=admin,
        entity_type="user",
        entity_id=user.id,
        summary=f"Utente creato con ruolo {payload.role}",
        request=request,
    )
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserRead, summary="Aggiorna un utente")
def update_user(
    user_id: int, payload: UserUpdate, request: Request, db: DbSession, admin: AdminUser
):
    target = db.get(User, user_id)
    if target is None:
        raise not_found("Utente")

    changes = payload.model_dump(exclude_unset=True)
    # Non si puo' rimuovere l'ultimo amministratore attivo: l'app resterebbe
    # senza nessuno in grado di configurarla.
    if target.is_admin and (
        changes.get("role") not in (None, UserRole.ADMIN) or changes.get("is_active") is False
    ):
        remaining = db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN, User.is_active.is_(True), User.id != target.id
            )
        )
        if not remaining:
            raise bad_request(
                "Impossibile procedere: resterebbe l'applicazione senza amministratori attivi."
            )

    for field, value in changes.items():
        setattr(target, field, value)

    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE if "role" in changes else AuditAction.UPDATE,
        user=admin,
        entity_type="user",
        entity_id=target.id,
        summary=f"Utente aggiornato: {', '.join(changes)}",
        request=request,
    )
    db.commit()
    return target


@router.delete("/users/{user_id}", response_model=Message, summary="Disattiva un utente")
def deactivate_user(user_id: int, request: Request, db: DbSession, admin: AdminUser):
    target = db.get(User, user_id)
    if target is None:
        raise not_found("Utente")
    if target.id == admin.id:
        raise bad_request("Non e' possibile disattivare il proprio account.")

    if target.is_admin:
        remaining = db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN, User.is_active.is_(True), User.id != target.id
            )
        )
        if not remaining:
            raise bad_request("Deve restare almeno un amministratore attivo.")

    # Disattivazione, non cancellazione: i riferimenti storici in audit e
    # documenti restano leggibili.
    target.is_active = False
    target.sessions_valid_from = _revocation_timestamp()
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=admin,
        entity_type="user",
        entity_id=target.id,
        summary="Utente disattivato",
        request=request,
    )
    db.commit()
    return Message(detail="Utente disattivato.")


# ------------------------------------------------------------- permessi granulari
@router.get("/grants", response_model=list[AccessGrantRead], summary="Permessi granulari")
def list_grants(db: DbSession, admin: AdminUser, user_id: int | None = None):
    stmt = select(AccessGrant)
    if user_id is not None:
        stmt = stmt.where(AccessGrant.user_id == user_id)
    return db.scalars(stmt.order_by(AccessGrant.user_id, AccessGrant.scope_type)).all()


@router.post(
    "/grants",
    response_model=AccessGrantRead,
    status_code=status.HTTP_201_CREATED,
    summary="Concede un permesso granulare",
)
def create_grant(payload: AccessGrantCreate, request: Request, db: DbSession, admin: AdminUser):
    if db.get(User, payload.user_id) is None:
        raise not_found("Utente")

    valid = {"read", "upload", "edit", "export", "delete"}
    unknown = set(payload.permissions) - valid
    if unknown:
        raise bad_request(f"Permessi non riconosciuti: {sorted(unknown)}.")

    grant = db.scalar(
        select(AccessGrant).where(
            AccessGrant.user_id == payload.user_id,
            AccessGrant.scope_type == payload.scope_type,
            AccessGrant.scope_id.is_(None)
            if payload.scope_id is None
            else AccessGrant.scope_id == payload.scope_id,
        )
    )
    if grant is None:
        grant = AccessGrant(
            user_id=payload.user_id,
            scope_type=payload.scope_type,
            scope_id=payload.scope_id,
        )
        db.add(grant)
    grant.permissions = sorted(set(payload.permissions))

    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=admin,
        entity_type="access_grant",
        entity_id=payload.user_id,
        summary=f"Permessi {payload.scope_type} aggiornati",
        request=request,
    )
    db.commit()
    return grant


@router.delete("/grants/{grant_id}", response_model=Message, summary="Revoca un permesso granulare")
def delete_grant(grant_id: int, request: Request, db: DbSession, admin: AdminUser):
    grant = db.get(AccessGrant, grant_id)
    if grant is None:
        raise not_found("Permesso")
    db.delete(grant)
    audit.record(
        db,
        AuditAction.PERMISSION_CHANGE,
        user=admin,
        entity_type="access_grant",
        entity_id=grant_id,
        summary="Permesso revocato",
        request=request,
    )
    db.commit()
    return Message(detail="Permesso revocato.")
