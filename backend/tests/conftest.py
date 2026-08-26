"""Configurazione della suite di test.

Ogni test parte da un database SQLite pulito e da directory dati temporanee:
nessun test tocca dati reali o l'ambiente Docker.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Le variabili d'ambiente vanno impostate PRIMA di importare i moduli
# applicativi, perche' `Settings` viene istanziata al momento dell'import.
_TEMP_ROOT = Path(tempfile.mkdtemp(prefix="cicasa-test-"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite+pysqlite:///{_TEMP_ROOT / 'test.db'}",
        "DOCUMENTS_DIR": str(_TEMP_ROOT / "documents"),
        "PREVIEWS_DIR": str(_TEMP_ROOT / "previews"),
        "EXPORTS_DIR": str(_TEMP_ROOT / "exports"),
        "BACKUPS_DIR": str(_TEMP_ROOT / "backups"),
        "LOGS_DIR": str(_TEMP_ROOT / "logs"),
        "SECRET_KEY": "test-secret-key-not-for-production-use-only",
        "MASTER_ENCRYPTION_KEY": "a" * 64,
        "ENCRYPT_DOCUMENTS_AT_REST": "true",
        "COOKIE_SECURE": "false",
        "ENABLE_PREVIEWS": "false",
        "ENABLE_SCHEDULER": "false",
        "SEED_DEMO_DATA": "false",
        "LOG_JSON": "false",
        "LOG_LEVEL": "WARNING",
        "FIRST_ADMIN_EMAIL": "admin@test.local",
        "FIRST_ADMIN_PASSWORD": "AdminPassword123",
        "FIRST_ADMIN_NAME": "Admin Test",
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _prepare_environment():
    settings.ensure_data_dirs()
    yield


@pytest.fixture
def db():
    """Database vuoto per ogni test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def seeded(db):
    """Database con categorie, tag e amministratore iniziale."""
    from app.db import bootstrap

    bootstrap.seed_tax_categories(db)
    bootstrap.seed_tags(db)
    from app.services import categories as category_service

    category_service.seed_default_tree(db)
    admin = bootstrap.create_first_admin(db)
    db.commit()
    return {"db": db, "admin": admin}


@pytest.fixture
def client(seeded):
    """Client HTTP non autenticato."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def admin_client(client):
    """Client autenticato come amministratore."""
    response = client.post(
        "/api/auth/login",
        json={
            "email": "admin@test.local",
            "password": "AdminPassword123",
            "remember_me": True,
        },
    )
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def sample_pdf() -> bytes:
    """PDF minimo ma valido, sufficiente per gli upload di test."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\n"
        b"trailer<</Root 1 0 R>>\n"
        b"%%EOF\n"
    )
