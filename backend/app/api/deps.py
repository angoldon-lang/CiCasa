"""Dipendenze FastAPI: sessione DB, utente corrente, guardie di ruolo."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.enums import Permission
from app.models.user import User
from app.services.permissions import PermissionDenied

ACCESS_COOKIE_NAME = "cicasa_session"
REFRESH_COOKIE_NAME = "cicasa_refresh"

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sessione non valida o scaduta. Effettuare di nuovo l'accesso.",
    headers={"WWW-Authenticate": "Bearer"},
)

DbSession = Annotated[Session, Depends(get_db)]


def _token_from_request(request: Request, cookie_token: str | None) -> str | None:
    """Accetta il token dal cookie HttpOnly o dall'header Authorization.

    Il cookie e' il canale usato dalla PWA; l'header serve a script e
    integrazioni locali (backup, monitoraggio).
    """
    if cookie_token:
        return cookie_token
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return None


def get_current_user(
    request: Request,
    db: DbSession,
    cicasa_session: Annotated[str | None, Cookie(alias=ACCESS_COOKIE_NAME)] = None,
) -> User:
    token = _token_from_request(request, cicasa_session)
    if not token:
        raise CREDENTIALS_ERROR

    try:
        payload = decode_token(token, expected_type="access")
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessione scaduta. Effettuare di nuovo l'accesso.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise CREDENTIALS_ERROR from exc

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CREDENTIALS_ERROR from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Utente non attivo o inesistente.",
        )

    # Revoca globale: un cambio password invalida i token emessi prima.
    if user.sessions_valid_from is not None:
        issued_at = payload.get("iat")
        if issued_at is not None:
            issued = datetime.fromtimestamp(int(issued_at), tz=UTC)
            valid_from = user.sessions_valid_from
            if valid_from.tzinfo is None:
                valid_from = valid_from.replace(tzinfo=UTC)
            if issued < valid_from:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Sessione revocata. Effettuare di nuovo l'accesso.",
                )

    request.state.user = user
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Questa operazione richiede il ruolo di amministratore.",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def require_permission(permission: Permission):
    """Costruisce una dipendenza che pretende un permesso di base."""

    def _dependency(user: CurrentUser) -> User:
        if permission not in user.base_permissions():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permesso «{permission}» non concesso a questo ruolo.",
            )
        return user

    return _dependency


UploaderUser = Annotated[User, Depends(require_permission(Permission.UPLOAD))]
EditorUser = Annotated[User, Depends(require_permission(Permission.EDIT))]
ExporterUser = Annotated[User, Depends(require_permission(Permission.EXPORT))]
DeleterUser = Annotated[User, Depends(require_permission(Permission.DELETE))]


def not_found(entity: str = "Elemento") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{entity} non trovato.")


def bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def forbidden(error: PermissionDenied | str) -> HTTPException:
    detail = error.message if isinstance(error, PermissionDenied) else str(error)
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
