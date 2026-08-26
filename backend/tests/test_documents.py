"""Test del DMS: upload, ricerca, categorie multilivello, download."""

from __future__ import annotations

import json

from app.core.config import settings
from app.services import storage


def _upload(client, filename, content, mime, **metadata):
    return client.post(
        "/api/documents/upload",
        files={"file": (filename, content, mime)},
        data={"metadata": json.dumps(metadata)},
    )


class TestUpload:
    def test_upload_pdf_creates_document(self, admin_client, sample_pdf):
        response = _upload(
            admin_client,
            "bolletta.pdf",
            sample_pdf,
            "application/pdf",
            title="Bolletta luce marzo",
            data_class="personal",
            document_date="2026-03-15",
            amount="128.40",
            issuer="Enel",
            tags=["Da pagare"],
        )
        assert response.status_code == 201, response.text
        document = response.json()["document"]
        assert document["title"] == "Bolletta luce marzo"
        assert document["issuer"] == "Enel"
        assert document["amount"] == "128.40"
        # L'anno fiscale si deduce dalla data del documento.
        assert document["fiscal_year"] == 2026
        assert [t["name"] for t in document["tags"]] == ["Da pagare"]
        assert document["file"]["mime_type"] == "application/pdf"
        assert document["file"]["is_encrypted"] is True

    def test_photo_upload_from_camera(self, admin_client):
        """Simula lo scatto da iPhone: JPEG inviato come multipart."""
        jpeg = (
            bytes.fromhex("ffd8ffe000104a46494600010100000100010000") + b"\x00" * 64 + b"\xff\xd9"
        )
        response = _upload(
            admin_client, "IMG_0421.JPG", jpeg, "image/jpeg", title="Scontrino lavatrice"
        )
        assert response.status_code == 201, response.text
        assert response.json()["document"]["file"]["mime_type"] == "image/jpeg"

    def test_rejects_unsupported_type(self, admin_client):
        response = _upload(admin_client, "script.sh", b"#!/bin/sh\nrm -rf /", "application/x-sh")
        assert response.status_code == 400
        assert "non ammesso" in response.json()["detail"]

    def test_rejects_empty_file(self, admin_client):
        response = _upload(admin_client, "vuoto.pdf", b"", "application/pdf")
        assert response.status_code == 400

    def test_rejects_oversized_file(self, admin_client, monkeypatch):
        monkeypatch.setattr(settings, "max_upload_mb", 1)
        oversized = b"%PDF-1.4\n" + b"x" * (2 * 1024 * 1024)
        response = _upload(admin_client, "grande.pdf", oversized, "application/pdf")
        assert response.status_code == 400
        assert "troppo grande" in response.json()["detail"].lower()

    def test_duplicate_detection(self, admin_client, sample_pdf):
        first = _upload(admin_client, "doc.pdf", sample_pdf, "application/pdf", title="Originale")
        second = _upload(admin_client, "doc.pdf", sample_pdf, "application/pdf", title="Copia")
        assert second.status_code == 201
        assert second.json()["duplicate_of"] == first.json()["document"]["id"]
        assert second.json()["warning"] is not None
        assert second.json()["document"]["is_duplicate"] is True

    def test_file_on_disk_is_encrypted(self, admin_client, sample_pdf, db):
        """Il file su disco non deve contenere il testo in chiaro."""
        marker = b"CODICE-FISCALE-RISERVATO"
        content = sample_pdf + marker
        response = _upload(
            admin_client,
            "riservato.pdf",
            content,
            "application/pdf",
            title="Documento riservato",
            data_class="health",
        )
        assert response.status_code == 201

        from sqlalchemy import select

        from app.models.document import FileBlob

        blob = db.scalars(select(FileBlob).order_by(FileBlob.id.desc())).first()
        assert blob.is_encrypted is True

        raw = storage.absolute_path(blob.relative_path).read_bytes()
        assert marker not in raw
        assert b"%PDF" not in raw

        # Attraverso l'API il contenuto torna identico all'originale.
        document_id = response.json()["document"]["id"]
        download = admin_client.get(f"/api/documents/{document_id}/download")
        assert download.status_code == 200
        assert download.content == content

    def test_public_home_documents_are_not_encrypted(self, admin_client, sample_pdf):
        """I manuali non contengono dati personali: niente cifratura inutile."""
        response = _upload(
            admin_client,
            "manuale.pdf",
            sample_pdf,
            "application/pdf",
            title="Manuale lavatrice",
            data_class="public_home",
        )
        assert response.json()["document"]["file"]["is_encrypted"] is False

    def test_path_traversal_in_filename_is_neutralised(self, admin_client, sample_pdf):
        response = _upload(admin_client, "../../../etc/passwd.pdf", sample_pdf, "application/pdf")
        assert response.status_code == 201
        filename = response.json()["document"]["file"]["original_filename"]
        assert ".." not in filename and "/" not in filename


class TestSearch:
    def _populate(self, admin_client, sample_pdf):
        _upload(
            admin_client,
            "luce.pdf",
            sample_pdf + b"a",
            "application/pdf",
            title="Bolletta Enel gennaio",
            issuer="Enel",
            document_date="2026-01-10",
            tags=["Pagato"],
        )
        _upload(
            admin_client,
            "gas.pdf",
            sample_pdf + b"b",
            "application/pdf",
            title="Bolletta Hera febbraio",
            issuer="Hera",
            document_date="2026-02-10",
            tags=["Da pagare"],
        )
        _upload(
            admin_client,
            "polizza.pdf",
            sample_pdf + b"c",
            "application/pdf",
            title="Polizza casa",
            issuer="Generali",
            document_date="2025-06-01",
        )

    def test_full_text_search(self, admin_client, sample_pdf):
        self._populate(admin_client, sample_pdf)
        response = admin_client.get("/api/documents", params={"q": "Enel"})
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["title"] == "Bolletta Enel gennaio"

    def test_filter_by_year_and_tag(self, admin_client, sample_pdf):
        self._populate(admin_client, sample_pdf)
        assert admin_client.get("/api/documents", params={"fiscal_year": 2026}).json()["total"] == 2
        assert admin_client.get("/api/documents", params={"fiscal_year": 2025}).json()["total"] == 1

        tagged = admin_client.get("/api/documents", params={"tags": ["Da pagare"]})
        assert tagged.json()["total"] == 1
        assert tagged.json()["items"][0]["issuer"] == "Hera"

    def test_filter_by_date_range(self, admin_client, sample_pdf):
        self._populate(admin_client, sample_pdf)
        response = admin_client.get(
            "/api/documents", params={"date_from": "2026-01-01", "date_to": "2026-01-31"}
        )
        assert response.json()["total"] == 1

    def test_pagination(self, admin_client, sample_pdf):
        self._populate(admin_client, sample_pdf)
        page = admin_client.get("/api/documents", params={"page": 1, "page_size": 2}).json()
        assert len(page["items"]) == 2
        assert page["total"] == 3 and page["pages"] == 2


class TestCategories:
    def test_default_tree_has_at_least_three_levels(self, admin_client):
        """Criterio di accettazione: categorie funzionanti su almeno 3 livelli."""
        response = admin_client.get("/api/categories/tree")
        assert response.status_code == 200
        tree = response.json()

        def depth(nodes, level=1):
            return max(
                (depth(n["children"], level + 1) if n["children"] else level for n in nodes),
                default=level,
            )

        assert depth(tree) >= 3
        assert {n["name"] for n in tree} >= {"Famiglia", "Case"}

    def test_create_nested_category_and_filter(self, admin_client, sample_pdf):
        tree = admin_client.get("/api/categories/tree").json()
        famiglia = next(n for n in tree if n["name"] == "Famiglia")
        identita = next(n for n in famiglia["children"] if n["name"] == "Identità")

        created = admin_client.post(
            "/api/categories", json={"name": "Andrea", "parent_id": identita["id"]}
        )
        assert created.status_code == 201
        node = created.json()
        # La profondita' e' 0-based: Famiglia=0, Identita=1, Andrea=2 (3 livelli).
        assert node["depth"] == 2
        assert node["path"] == "famiglia/identita/andrea"

        _upload(
            admin_client,
            "ci.pdf",
            sample_pdf,
            "application/pdf",
            title="Carta identita",
            category_id=node["id"],
        )
        # La ricerca sul ramo superiore include le sottocategorie.
        response = admin_client.get(
            "/api/documents",
            params={"category_id": famiglia["id"], "include_subcategories": True},
        )
        assert response.json()["total"] == 1
        # Senza discendenti, il ramo superiore non contiene nulla.
        response = admin_client.get(
            "/api/documents",
            params={"category_id": famiglia["id"], "include_subcategories": False},
        )
        assert response.json()["total"] == 0

    def test_system_category_cannot_be_deleted(self, admin_client):
        tree = admin_client.get("/api/categories/tree").json()
        response = admin_client.delete(f"/api/categories/{tree[0]['id']}")
        assert response.status_code == 400
        assert "sistema" in response.json()["detail"]

    def test_category_with_documents_cannot_be_deleted(self, admin_client, sample_pdf):
        created = admin_client.post("/api/categories", json={"name": "Temporanea"}).json()
        _upload(admin_client, "x.pdf", sample_pdf, "application/pdf", category_id=created["id"])
        response = admin_client.delete(f"/api/categories/{created['id']}")
        assert response.status_code == 400
        assert "documenti" in response.json()["detail"]

    def test_cannot_move_category_into_own_descendant(self, admin_client):
        parent = admin_client.post("/api/categories", json={"name": "Ramo A"}).json()
        child = admin_client.post(
            "/api/categories", json={"name": "Ramo B", "parent_id": parent["id"]}
        ).json()
        response = admin_client.patch(
            f"/api/categories/{parent['id']}", json={"parent_id": child["id"]}
        )
        assert response.status_code == 400
        assert "discendente" in response.json()["detail"]


class TestDocumentLifecycle:
    def test_update_metadata(self, admin_client, sample_pdf):
        document_id = _upload(
            admin_client, "doc.pdf", sample_pdf, "application/pdf", title="Provvisorio"
        ).json()["document"]["id"]

        response = admin_client.patch(
            f"/api/documents/{document_id}",
            json={"title": "Definitivo", "amount": "99.99", "tags": ["Fiscale", "Urgente"]},
        )
        assert response.status_code == 200
        assert response.json()["title"] == "Definitivo"
        assert {t["name"] for t in response.json()["tags"]} == {"Fiscale", "Urgente"}

    def test_replace_keeps_previous_version(self, admin_client, sample_pdf):
        document_id = _upload(
            admin_client, "v1.pdf", sample_pdf, "application/pdf", title="Contratto"
        ).json()["document"]["id"]

        response = admin_client.post(
            f"/api/documents/{document_id}/replace",
            files={"file": ("v2.pdf", sample_pdf + b"versione2", "application/pdf")},
            data={"note": "Aggiornato dopo rinnovo"},
        )
        assert response.status_code == 200
        assert response.json()["version"] == 2

        versions = admin_client.get(f"/api/documents/{document_id}/versions").json()
        assert len(versions) == 1
        assert versions[0]["version"] == 1
        assert versions[0]["note"] == "Aggiornato dopo rinnovo"

    def test_archive_then_hard_delete(self, admin_client, sample_pdf, db):
        document_id = _upload(
            admin_client, "temp.pdf", sample_pdf, "application/pdf", title="Da eliminare"
        ).json()["document"]["id"]

        from sqlalchemy import select

        from app.models.document import Document, FileBlob

        blob_path = db.scalars(
            select(FileBlob.relative_path)
            .join(Document, Document.blob_id == FileBlob.id)
            .where(Document.id == document_id)
        ).first()
        assert storage.file_exists(blob_path)

        assert admin_client.delete(f"/api/documents/{document_id}").status_code == 200
        assert admin_client.get(f"/api/documents/{document_id}").json()["is_archived"] is True

        assert (
            admin_client.delete(f"/api/documents/{document_id}", params={"hard": True}).status_code
            == 200
        )
        assert admin_client.get(f"/api/documents/{document_id}").status_code == 404
        # Il file viene rimosso dal disco solo con la cancellazione definitiva.
        assert not storage.file_exists(blob_path)

    def test_expiry_creates_deadline(self, admin_client, sample_pdf):
        """Un documento con scadenza genera una voce nello scadenziario."""
        response = _upload(
            admin_client,
            "passaporto.pdf",
            sample_pdf,
            "application/pdf",
            title="Passaporto",
            expires_at="2027-05-20",
        )
        assert response.status_code == 201

        deadlines = admin_client.get("/api/deadlines", params={"source_type": "document"}).json()
        assert deadlines["total"] == 1
        assert deadlines["items"][0]["due_date"] == "2027-05-20"
        assert deadlines["items"][0]["auto_generated"] is True
