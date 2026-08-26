"""Albero delle categorie documentali (tassonomia multilivello)."""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentCategory
from app.models.enums import DataClass

MAX_DEPTH = 6

# Tassonomia iniziale di sistema, coerente con l'esempio del PRD.
# Formato: (nome, classe di dato, [figli])
DEFAULT_TREE: list[tuple[str, str, list]] = [
    (
        "Famiglia",
        DataClass.PERSONAL,
        [
            (
                "Identità",
                DataClass.PERSONAL,
                [
                    ("Carta d'identità", DataClass.PERSONAL, []),
                    ("Passaporto", DataClass.PERSONAL, []),
                    ("Patente", DataClass.PERSONAL, []),
                    ("Tessera sanitaria", DataClass.HEALTH, []),
                ],
            ),
            (
                "Sanità",
                DataClass.HEALTH,
                [
                    ("Referti", DataClass.HEALTH, []),
                    ("Spese mediche", DataClass.HEALTH, []),
                    ("Prescrizioni", DataClass.HEALTH, []),
                ],
            ),
            (
                "Finanza",
                DataClass.FINANCIAL,
                [
                    ("Conti correnti", DataClass.FINANCIAL, []),
                    ("Investimenti", DataClass.FINANCIAL, []),
                    ("Mutui e prestiti", DataClass.FINANCIAL, []),
                ],
            ),
            (
                "Assicurazioni",
                DataClass.PERSONAL,
                [
                    ("Auto", DataClass.PERSONAL, []),
                    ("Casa", DataClass.PERSONAL, []),
                    ("Persona", DataClass.PERSONAL, []),
                ],
            ),
            ("Fiscale", DataClass.FINANCIAL, []),
            ("Scuola e formazione", DataClass.PERSONAL, []),
            ("Lavoro", DataClass.PERSONAL, []),
        ],
    ),
    (
        "Case",
        DataClass.PERSONAL,
        [
            (
                "Condominio",
                DataClass.PERSONAL,
                [
                    ("Verbali assemblea", DataClass.PERSONAL, []),
                    ("Rate condominiali", DataClass.FINANCIAL, []),
                    ("Comunicazioni", DataClass.PERSONAL, []),
                ],
            ),
            (
                "Utenze",
                DataClass.PERSONAL,
                [
                    ("Energia elettrica", DataClass.PERSONAL, []),
                    ("Gas", DataClass.PERSONAL, []),
                    ("Acqua", DataClass.PERSONAL, []),
                    ("Internet e telefonia", DataClass.PERSONAL, []),
                    ("Rifiuti TARI", DataClass.PERSONAL, []),
                ],
            ),
            (
                "Inventario",
                DataClass.PUBLIC_HOME,
                [
                    ("Scontrini e fatture", DataClass.PERSONAL, []),
                    ("Garanzie", DataClass.PERSONAL, []),
                    ("Manuali", DataClass.PUBLIC_HOME, []),
                ],
            ),
            ("Manutenzioni", DataClass.PUBLIC_HOME, []),
            ("Atti e contratti", DataClass.FINANCIAL, []),
        ],
    ),
    (
        "Veicoli",
        DataClass.PERSONAL,
        [
            ("Libretti e proprietà", DataClass.PERSONAL, []),
            ("Assicurazione e bollo", DataClass.PERSONAL, []),
            ("Manutenzione", DataClass.PUBLIC_HOME, []),
        ],
    ),
    ("Altro", DataClass.PERSONAL, []),
]


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "categoria"


def compute_path(parent: DocumentCategory | None, slug: str) -> str:
    return f"{parent.path}/{slug}" if parent else slug


def create_category(
    db: Session,
    name: str,
    parent_id: int | None = None,
    data_class: str = DataClass.PERSONAL,
    icon: str | None = None,
    description: str | None = None,
    is_system: bool = False,
) -> DocumentCategory:
    """Crea una categoria verificando profondita' e unicita' fra fratelli."""
    parent = db.get(DocumentCategory, parent_id) if parent_id else None
    if parent_id and parent is None:
        raise ValueError("Categoria superiore inesistente.")
    if parent and parent.depth + 1 >= MAX_DEPTH:
        raise ValueError(f"Profondita' massima dell'albero raggiunta ({MAX_DEPTH} livelli).")

    base_slug = slugify(name)
    slug = base_slug
    counter = 2
    while db.scalar(
        select(DocumentCategory).where(
            DocumentCategory.parent_id == parent_id, DocumentCategory.slug == slug
        )
    ):
        slug = f"{base_slug}-{counter}"
        counter += 1

    siblings = db.scalars(
        select(DocumentCategory).where(DocumentCategory.parent_id == parent_id)
    ).all()

    category = DocumentCategory(
        name=name,
        slug=slug,
        parent_id=parent_id,
        path=compute_path(parent, slug),
        depth=(parent.depth + 1) if parent else 0,
        position=len(list(siblings)),
        data_class=data_class,
        icon=icon,
        description=description,
        is_system=is_system,
    )
    db.add(category)
    db.flush()
    return category


def rename_category(db: Session, category: DocumentCategory, name: str) -> DocumentCategory:
    """Rinomina una categoria e ricalcola i percorsi del sottoalbero."""
    category.name = name
    category.slug = slugify(name)
    parent = db.get(DocumentCategory, category.parent_id) if category.parent_id else None
    category.path = compute_path(parent, category.slug)
    _rebuild_subtree(db, category)
    db.flush()
    return category


def move_category(
    db: Session, category: DocumentCategory, new_parent_id: int | None
) -> DocumentCategory:
    """Sposta un ramo, impedendo cicli e sforamenti di profondita'."""
    if new_parent_id == category.id:
        raise ValueError("Una categoria non puo' essere figlia di se stessa.")

    new_parent = db.get(DocumentCategory, new_parent_id) if new_parent_id else None
    if new_parent_id and new_parent is None:
        raise ValueError("Categoria di destinazione inesistente.")
    if new_parent is not None:
        # Vietato spostare un ramo dentro un proprio discendente.
        if new_parent.path == category.path or new_parent.path.startswith(f"{category.path}/"):
            raise ValueError("Impossibile spostare una categoria dentro un suo discendente.")
        if new_parent.depth + 1 + _subtree_height(category) > MAX_DEPTH:
            raise ValueError(
                f"Lo spostamento supererebbe la profondita' massima ({MAX_DEPTH} livelli)."
            )

    category.parent_id = new_parent_id
    category.depth = (new_parent.depth + 1) if new_parent else 0
    category.path = compute_path(new_parent, category.slug)
    _rebuild_subtree(db, category)
    db.flush()
    return category


def _children(db: Session, category: DocumentCategory) -> list[DocumentCategory]:
    return list(
        db.scalars(select(DocumentCategory).where(DocumentCategory.parent_id == category.id)).all()
    )


def _rebuild_subtree(db: Session, category: DocumentCategory) -> None:
    for child in _children(db, category):
        child.path = compute_path(category, child.slug)
        child.depth = category.depth + 1
        _rebuild_subtree(db, child)


def _subtree_height(category: DocumentCategory) -> int:
    if not category.children:
        return 0
    return 1 + max(_subtree_height(child) for child in category.children)


def can_delete(db: Session, category: DocumentCategory) -> tuple[bool, str]:
    """Le categorie di sistema o non vuote non sono cancellabili."""
    if category.is_system:
        return False, "Le categorie di sistema non possono essere eliminate, solo rinominate."
    if _children(db, category):
        return False, "La categoria contiene sottocategorie: spostarle o eliminarle prima."
    in_use = db.scalar(select(Document).where(Document.category_id == category.id).limit(1))
    if in_use is not None:
        return False, "La categoria contiene documenti: spostarli prima di eliminarla."
    return True, ""


def build_tree(db: Session, counts: dict[int, int] | None = None) -> list[dict]:
    """Albero completo in forma annidata, pronto per la UI."""
    categories = list(
        db.scalars(
            select(DocumentCategory).order_by(
                DocumentCategory.depth, DocumentCategory.position, DocumentCategory.name
            )
        ).all()
    )
    nodes: dict[int, dict] = {
        c.id: {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "path": c.path,
            "depth": c.depth,
            "icon": c.icon,
            "data_class": c.data_class,
            "is_system": c.is_system,
            "parent_id": c.parent_id,
            "document_count": (counts or {}).get(c.id, 0),
            "children": [],
        }
        for c in categories
    }
    roots: list[dict] = []
    for category in categories:
        node = nodes[category.id]
        if category.parent_id and category.parent_id in nodes:
            nodes[category.parent_id]["children"].append(node)
        else:
            roots.append(node)

    def _rollup(node: dict) -> int:
        """Il conteggio di un nodo include quello dei discendenti."""
        total = node["document_count"]
        for child in node["children"]:
            total += _rollup(child)
        node["total_document_count"] = total
        return total

    for root in roots:
        _rollup(root)
    return roots


def descendant_ids(db: Session, category_id: int) -> list[int]:
    """ID della categoria e di tutti i suoi discendenti (filtro ricorsivo)."""
    category = db.get(DocumentCategory, category_id)
    if category is None:
        return []
    rows = db.scalars(
        select(DocumentCategory.id).where(
            (DocumentCategory.id == category_id)
            | (DocumentCategory.path.like(f"{category.path}/%"))
        )
    ).all()
    return list(rows)


def seed_default_tree(db: Session) -> int:
    """Crea la tassonomia iniziale se il database e' vuoto."""
    if db.scalar(select(DocumentCategory).limit(1)) is not None:
        return 0

    created = 0

    def _create(nodes: list[tuple[str, str, list]], parent_id: int | None) -> None:
        nonlocal created
        for name, data_class, children in nodes:
            category = create_category(
                db, name, parent_id=parent_id, data_class=data_class, is_system=True
            )
            created += 1
            if children:
                _create(children, category.id)

    _create(DEFAULT_TREE, None)
    db.flush()
    return created
