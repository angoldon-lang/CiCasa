"""Test del modulo fiscale e dell'export per il commercialista."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile


def _member(client, first="Andrea", last="Goldoni"):
    response = client.post(
        "/api/family-members",
        json={"first_name": first, "last_name": last, "family_role": "adult"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _upload(client, filename, content, **metadata):
    response = client.post(
        "/api/documents/upload",
        files={"file": (filename, content, "application/pdf")},
        data={"metadata": json.dumps(metadata)},
    )
    assert response.status_code == 201, response.text
    return response.json()["document"]


class TestTaxCategories:
    def test_standard_set_is_seeded(self, admin_client):
        """L'MVP parte con il set standard descritto nel PRD."""
        categories = admin_client.get("/api/tax-categories").json()
        codes = [c["code"] for c in categories]
        assert codes == [
            "00",
            "01",
            "02",
            "03",
            "04",
            "05",
            "06",
            "07",
            "08",
            "09",
            "10",
            "11",
            "12",
            "99",
        ]
        spese_mediche = next(c for c in categories if c["code"] == "02")
        assert spese_mediche["name"] == "Spese Mediche"
        assert spese_mediche["folder_name"] == "02_Spese_Mediche"
        assert spese_mediche["is_deductible"] is True

    def test_system_category_is_not_deletable(self, admin_client):
        category = admin_client.get("/api/tax-categories").json()[0]
        response = admin_client.delete(f"/api/tax-categories/{category['id']}")
        assert response.status_code == 400
        assert "standard" in response.json()["detail"]

    def test_admin_can_add_custom_category(self, admin_client):
        response = admin_client.post(
            "/api/tax-categories",
            json={"code": "50", "name": "Spese Veterinarie", "is_deductible": True},
        )
        assert response.status_code == 201
        assert response.json()["folder_name"] == "50_Spese_Veterinarie"


class TestTaxCollection:
    def test_isolation_by_member_and_year(self, admin_client):
        """Criterio di accettazione: documenti separati per familiare e anno."""
        andrea = _member(admin_client, "Andrea", "Goldoni")
        giulia = _member(admin_client, "Giulia", "Rossi")

        for member in (andrea, giulia):
            for year in (2025, 2026):
                response = admin_client.post(
                    "/api/tax-years", json={"member_id": member["id"], "year": year}
                )
                assert response.status_code == 201, response.text

        andrea_years = admin_client.get("/api/tax-years", params={"member_id": andrea["id"]}).json()
        assert len(andrea_years) == 2
        assert {y["year"] for y in andrea_years} == {2025, 2026}
        assert all(y["member_id"] == andrea["id"] for y in andrea_years)

        detail = admin_client.get(f"/api/tax/{giulia['id']}/2026").json()
        assert detail["member_name"] == "Giulia Rossi"
        assert detail["year"] == 2026
        assert detail["document_count"] == 0

    def test_duplicate_year_rejected(self, admin_client):
        member = _member(admin_client)
        admin_client.post("/api/tax-years", json={"member_id": member["id"], "year": 2026})
        response = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        )
        assert response.status_code == 400
        assert "esiste gia'" in response.json()["detail"]

    def test_opening_year_creates_reminder(self, admin_client):
        member = _member(admin_client)
        admin_client.post("/api/tax-years", json={"member_id": member["id"], "year": 2026})

        deadlines = admin_client.get("/api/deadlines", params={"source_type": "tax"}).json()
        assert deadlines["total"] == 1
        assert "commercialista" in deadlines["items"][0]["title"]
        assert deadlines["items"][0]["due_date"] == "2027-09-30"

    def test_submitting_closes_reminder(self, admin_client):
        member = _member(admin_client)
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()

        admin_client.patch(f"/api/tax-years/{tax_year['id']}", json={"status": "submitted"})
        assert (
            admin_client.get("/api/deadlines", params={"source_type": "tax"}).json()["total"] == 0
        )

    def test_add_documents_and_totals(self, admin_client, sample_pdf):
        member = _member(admin_client)
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()
        categories = {c["code"]: c["id"] for c in admin_client.get("/api/tax-categories").json()}

        entries = [
            ("02", "Fattura dentista", "320.00", "Studio Dentistico Bianchi"),
            ("02", "Visita specialistica", "180.00", "Poliambulatorio"),
            ("03", "Scontrino farmacia", "24.50", "Farmacia Centrale"),
        ]
        for code, title, amount, issuer in entries:
            document = _upload(
                admin_client, f"{title}.pdf", sample_pdf + title.encode(), title=title
            )
            response = admin_client.post(
                f"/api/tax-years/{tax_year['id']}/documents",
                json={
                    "document_id": document["id"],
                    "category_id": categories[code],
                    "amount": amount,
                    "issuer": issuer,
                    "document_date": "2026-04-10",
                    "is_deductible": True,
                },
            )
            assert response.status_code == 201, response.text

        detail = admin_client.get(f"/api/tax/{member['id']}/2026").json()
        assert detail["document_count"] == 3
        assert detail["total_amount"] == "524.50"
        assert detail["to_verify_count"] == 3
        assert detail["by_category"]["Spese Mediche"]["count"] == 2
        assert detail["by_category"]["Spese Mediche"]["total"] == "500.00"

    def test_excluded_documents_are_not_counted(self, admin_client, sample_pdf):
        member = _member(admin_client)
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()
        category = admin_client.get("/api/tax-categories").json()[2]["id"]

        document = _upload(admin_client, "doppione.pdf", sample_pdf, title="Doppione")
        tax_doc = admin_client.post(
            f"/api/tax-years/{tax_year['id']}/documents",
            json={"document_id": document["id"], "category_id": category, "amount": "100.00"},
        ).json()

        assert admin_client.get(f"/api/tax/{member['id']}/2026").json()["total_amount"] == "100.00"

        admin_client.patch(
            f"/api/tax-documents/{tax_doc['id']}", json={"verification_status": "duplicate"}
        )
        assert admin_client.get(f"/api/tax/{member['id']}/2026").json()["total_amount"] == "0"

    def test_same_document_cannot_be_added_twice(self, admin_client, sample_pdf):
        member = _member(admin_client)
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()
        category = admin_client.get("/api/tax-categories").json()[1]["id"]
        document = _upload(admin_client, "cu.pdf", sample_pdf, title="CU 2026")

        payload = {"document_id": document["id"], "category_id": category}
        assert (
            admin_client.post(
                f"/api/tax-years/{tax_year['id']}/documents", json=payload
            ).status_code
            == 201
        )
        response = admin_client.post(f"/api/tax-years/{tax_year['id']}/documents", json=payload)
        assert response.status_code == 400
        assert "gia' presente" in response.json()["detail"]


class TestAccountantExport:
    def _prepare(self, admin_client, sample_pdf):
        member = _member(admin_client, "Andrea", "Goldoni")
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()
        categories = {c["code"]: c["id"] for c in admin_client.get("/api/tax-categories").json()}

        entries = [
            ("01", "CU 2026", "28500.00", "2026-03-01", "valid"),
            ("02", "Fattura dentista", "320.00", "2026-04-10", "valid"),
            ("02", "Occhiali da vista", "250.00", "2026-05-22", "to_check"),
            ("04", "Interessi mutuo", "1850.00", "2026-02-15", "valid"),
            ("99", "Ricevuta esclusa", "50.00", "2026-06-01", "excluded"),
        ]
        for code, title, amount, doc_date, verification in entries:
            document = _upload(
                admin_client,
                f"{title}.pdf",
                sample_pdf + title.encode(),
                title=title,
                data_class="financial",
            )
            tax_doc = admin_client.post(
                f"/api/tax-years/{tax_year['id']}/documents",
                json={
                    "document_id": document["id"],
                    "category_id": categories[code],
                    "amount": amount,
                    "document_date": doc_date,
                    "issuer": f"Emittente {code}",
                },
            ).json()
            if verification != "to_check":
                admin_client.patch(
                    f"/api/tax-documents/{tax_doc['id']}",
                    json={"verification_status": verification},
                )
        return member, tax_year

    def test_preview_separates_included_and_excluded(self, admin_client, sample_pdf):
        _, tax_year = self._prepare(admin_client, sample_pdf)

        preview = admin_client.get(f"/api/tax-export/preview/{tax_year['id']}").json()
        assert preview["included_count"] == 4
        assert preview["excluded_count"] == 1
        assert preview["member_name"] == "Andrea Goldoni"
        assert preview["totals_by_category"]["Spese Mediche"] == "570.00"
        assert preview["total_amount"] == "30920.00"

    def test_zip_structure_and_manifest(self, admin_client, sample_pdf):
        """Criterio di accettazione: ZIP con cartelle per categoria e manifest."""
        member, tax_year = self._prepare(admin_client, sample_pdf)

        job = admin_client.post("/api/tax-export", json={"tax_year_id": tax_year["id"]})
        assert job.status_code == 201, job.text
        job_data = job.json()
        assert job_data["status"] == "completed"
        assert job_data["document_count"] == 4
        assert job_data["excluded_count"] == 1
        assert job_data["total_amount"] == "30920.00"
        assert job_data["filename"].startswith("Dichiarazione_2026_Andrea_Goldoni")
        assert job_data["filename"].endswith(".zip")
        assert len(job_data["sha256"]) == 64

        download = admin_client.get(f"/api/tax-export/{job_data['uid']}/download")
        assert download.status_code == 200
        assert download.headers["content-type"] == "application/zip"
        # L'hash dichiarato deve corrispondere al file effettivamente ricevuto.
        assert hashlib.sha256(download.content).hexdigest() == job_data["sha256"]

        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            names = archive.namelist()

            assert "00_README_Riepilogo.txt" in names
            assert "manifest_documenti.csv" in names

            folders = {n.split("/")[0] for n in names if "/" in n}
            assert folders == {
                "01_CU_Redditi_Lavoro",
                "02_Spese_Mediche",
                "04_Mutuo_Interessi",
                "99_Altro",
            }
            # Il documento escluso non deve comparire nello ZIP.
            assert not any("Ricevuta esclusa" in n for n in names)
            # I file sono prefissati dalla data, per un ordinamento naturale.
            assert any(n.startswith("02_Spese_Mediche/2026-04-10_") for n in names)

            # --- manifest ---------------------------------------------------
            raw = archive.read("manifest_documenti.csv").decode("utf-8-sig")
            rows = list(csv.DictReader(io.StringIO(raw), delimiter=";"))
            assert len(rows) == 4
            assert set(rows[0]) >= {
                "filename",
                "category",
                "date",
                "amount",
                "member",
                "notes",
                "sha256",
            }
            assert all(r["member"] == "Andrea Goldoni" for r in rows)
            assert all(len(r["sha256"]) == 64 for r in rows)

            # L'hash del manifest deve coincidere con il contenuto in chiaro
            # effettivamente presente nello ZIP.
            for row in rows:
                folder = next(n for n in names if n.endswith("/" + row["filename"]))
                assert hashlib.sha256(archive.read(folder)).hexdigest() == row["sha256"]

            # --- riepilogo leggibile ---------------------------------------
            readme = archive.read("00_README_Riepilogo.txt").decode("utf-8")
            assert "ANNO D'IMPOSTA 2026" in readme
            assert "Andrea Goldoni" in readme
            assert "Documenti inclusi  : 4" in readme
            assert "Documenti esclusi  : 1" in readme
            assert "30920.00 EUR" in readme

    def test_originals_are_untouched(self, admin_client, sample_pdf, db):
        """Requisito: lo ZIP non deve alterare i documenti originali."""
        from sqlalchemy import select

        from app.models.document import FileBlob

        _, tax_year = self._prepare(admin_client, sample_pdf)
        before = {
            b.id: (b.sha256, b.relative_path, b.size_bytes)
            for b in db.scalars(select(FileBlob)).all()
        }

        admin_client.post("/api/tax-export", json={"tax_year_id": tax_year["id"]})

        db.expire_all()
        after = {
            b.id: (b.sha256, b.relative_path, b.size_bytes)
            for b in db.scalars(select(FileBlob)).all()
        }
        assert before == after

        from app.services import storage

        for _, path, _ in after.values():
            assert storage.file_exists(path)

    def test_export_is_tracked(self, admin_client, sample_pdf):
        member, tax_year = self._prepare(admin_client, sample_pdf)
        admin_client.post("/api/tax-export", json={"tax_year_id": tax_year["id"]})

        history = admin_client.get("/api/tax-export").json()
        assert len(history) == 1
        assert history[0]["member_name"] == "Andrea Goldoni"
        assert history[0]["expires_at"] is not None

        # L'ultimo export compare nel dettaglio della raccolta.
        detail = admin_client.get(f"/api/tax/{member['id']}/2026").json()
        assert detail["last_export"]["document_count"] == 4

        # E nell'audit.
        audit = admin_client.get("/api/audit", params={"action": "export"}).json()
        assert audit["total"] >= 1

    def test_empty_collection_is_refused(self, admin_client):
        member = _member(admin_client)
        tax_year = admin_client.post(
            "/api/tax-years", json={"member_id": member["id"], "year": 2026}
        ).json()

        response = admin_client.post("/api/tax-export", json={"tax_year_id": tax_year["id"]})
        assert response.status_code == 400
        assert "Nessun documento esportabile" in response.json()["detail"]

    def test_deleted_export_is_not_downloadable(self, admin_client, sample_pdf):
        _, tax_year = self._prepare(admin_client, sample_pdf)
        job = admin_client.post("/api/tax-export", json={"tax_year_id": tax_year["id"]}).json()

        assert admin_client.delete(f"/api/tax-export/{job['uid']}").status_code == 200
        response = admin_client.get(f"/api/tax-export/{job['uid']}/download")
        assert response.status_code == 400
