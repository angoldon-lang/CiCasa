"""Motore di autorizzazione: ruoli + permessi granulari per ambito.

Un'operazione e' consentita se:
  1. il ruolo dell'utente include il permesso richiesto, E
  2. la classe di dato dell'oggetto e' fra quelle visibili al ruolo, E
  3. esiste un grant compatibile con l'ambito (casa, familiare, categoria,
     fiscale), oppure l'utente non ha alcun grant restrittivo per quel tipo
     di ambito (nessun grant = nessuna restrizione aggiuntiva).

Gli amministratori bypassano ogni controllo.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.enums import DataClass, Permission, UserRole
from app.models.user import AccessGrant, User

ScopeType = str  # 'property' | 'member' | 'category' | 'tax'
SCOPE_TYPES: tuple[str, ...] = ("property", "member", "category", "tax")


class PermissionDenied(PermissionError):
    """L'utente non e' autorizzato all'operazione richiesta."""

    def __init__(self, message: str = "Operazione non consentita per questo utente."):
        super().__init__(message)
        self.message = message


# ------------------------------------------------------------------- grant utils
def _grants_for(db: Session, user: User, scope_type: ScopeType) -> list[AccessGrant]:
    return list(
        db.scalars(
            select(AccessGrant).where(
                AccessGrant.user_id == user.id,
                AccessGrant.scope_type == scope_type,
            )
        ).all()
    )


def has_scope_access(
    db: Session,
    user: User,
    scope_type: ScopeType,
    scope_id: int | None,
    permission: Permission = Permission.READ,
) -> bool:
    """Verifica l'accesso a un ambito specifico."""
    if user.is_admin:
        return True
    if permission not in user.base_permissions():
        return False

    grants = _grants_for(db, user, scope_type)
    if not grants:
        # Nessuna restrizione configurata per questo tipo di ambito.
        return True
    for grant in grants:
        if grant.scope_id is not None and grant.scope_id != scope_id:
            continue
        if str(permission) in (grant.permissions or []):
            return True
    return False


def accessible_scope_ids(
    db: Session, user: User, scope_type: ScopeType, permission: Permission = Permission.READ
) -> list[int] | None:
    """ID consentiti per un ambito, o `None` se non ci sono restrizioni."""
    if user.is_admin:
        return None
    grants = _grants_for(db, user, scope_type)
    if not grants:
        return None
    if any(g.scope_id is None and str(permission) in (g.permissions or []) for g in grants):
        return None
    return [
        g.scope_id
        for g in grants
        if g.scope_id is not None and str(permission) in (g.permissions or [])
    ]


# --------------------------------------------------------------------- documenti
def can_access_data_class(user: User, data_class: str | DataClass) -> bool:
    return str(data_class) in {str(dc) for dc in user.allowed_data_classes()}


def can_access_document(
    db: Session, user: User, document: Document, permission: Permission = Permission.READ
) -> bool:
    """Controllo completo su un documento, incrociando classe di dato e ambiti."""
    if user.is_admin:
        return True
    if permission not in user.base_permissions():
        return False
    if not can_access_data_class(user, document.data_class):
        return False

    # L'ospite tecnico vede solo manuali e schede tecniche.
    if user.role == UserRole.TECH_GUEST and document.data_class != DataClass.PUBLIC_HOME:
        return False

    # Un documento personale altrui non e' visibile ai ruoli non adulti.
    if (
        document.owner_member_id is not None
        and user.role in (UserRole.READER, UserRole.MINOR)
        and document.owner_member_id != user.family_member_id
    ):
        return False

    if document.property_id is not None and not has_scope_access(
        db, user, "property", document.property_id, permission
    ):
        return False
    if document.owner_member_id is not None and not has_scope_access(
        db, user, "member", document.owner_member_id, permission
    ):
        return False
    return document.category_id is None or has_scope_access(
        db, user, "category", document.category_id, permission
    )


def require(condition: bool, message: str = "Operazione non consentita.") -> None:
    if not condition:
        raise PermissionDenied(message)


def require_admin(user: User) -> None:
    require(user.is_admin, "Questa operazione richiede il ruolo di amministratore.")


def visible_data_classes(user: User) -> list[str]:
    return sorted(str(dc) for dc in user.allowed_data_classes())
