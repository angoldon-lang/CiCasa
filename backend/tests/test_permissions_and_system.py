"""Test dei permessi granulari, dell'audit e delle funzioni di sistema."""

from __future__ import annotations

import json
from datetime import date, timedelta


def _user(admin_client, email, role="adult"):
    response = admin_client.post(
        "/api/auth/users",
        json={
            "email": email,
            "full_name": f"Utente {email}",
            "password": "UtentePassword123",
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _login(client, email):
    client.post("/api/auth/logout")
    response = client.post(
        "/api/auth/login", json={"email": email, "password": "UtentePassword123"}
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestScopedPermissions:
    def test_grant_limits_visibility_to_one_property(self, admin_client, sample_pdf):
        """Un grant su una casa nasconde tutto il resto, documenti compresi."""
        casa_a = admin_client.post(
            "/api/properties", json={"name": "Casa A", "property_type": "primary"}
        ).json()
        casa_b = admin_client.post(
            "/api/properties", json={"name": "Casa B", "property_type": "secondary"}
        ).json()

        for prop, title in ((casa_a, "Doc A"), (casa_b, "Doc B")):
            admin_client.post(
                "/api/documents/upload",
                files={"file": (f"{title}.pdf", sample_pdf + title.encode(), "application/pdf")},
                data={"metadata": json.dumps({"title": title, "property_id": prop["id"]})},
            )
            admin_client.post(
                "/api/utility-bills",
                json={
                    "property_id": prop["id"],
                    "amount": "50.00",
                    "due_date": (date.today() + timedelta(days=5)).isoformat(),
                },
            )

        user = _user(admin_client, "vicino@casa.lan")
        admin_client.post(
            "/api/auth/grants",
            json={
                "user_id": user["id"],
                "scope_type": "property",
                "scope_id": casa_a["id"],
                "permissions": ["read", "upload", "edit"],
            },
        )

        _login(admin_client, "vicino@casa.lan")

        properties = admin_client.get("/api/properties").json()
        assert [p["name"] for p in properties] == ["Casa A"]
        assert admin_client.get(f"/api/properties/{casa_b['id']}").status_code == 403

        documents = admin_client.get("/api/documents").json()
        assert [d["title"] for d in documents["items"]] == ["Doc A"]

        bills = admin_client.get("/api/utility-bills").json()
        assert bills["total"] == 1
        assert bills["items"][0]["property_id"] == casa_a["id"]

        deadlines = admin_client.get("/api/deadlines").json()
        assert deadlines["total"] == 1

    def test_grant_without_upload_blocks_writes(self, admin_client):
        casa = admin_client.post(
            "/api/properties", json={"name": "Casa A", "property_type": "primary"}
        ).json()
        user = _user(admin_client, "sololettura@casa.lan")
        admin_client.post(
            "/api/auth/grants",
            json={
                "user_id": user["id"],
                "scope_type": "property",
                "scope_id": casa["id"],
                "permissions": ["read"],
            },
        )

        _login(admin_client, "sololettura@casa.lan")
        assert admin_client.get(f"/api/properties/{casa['id']}").status_code == 200
        response = admin_client.patch(
            f"/api/properties/{casa['id']}", json={"notes": "modifica non consentita"}
        )
        assert response.status_code == 403

    def test_tax_area_is_isolated_between_members(self, admin_client):
        andrea = admin_client.post(
            "/api/family-members", json={"first_name": "Andrea", "last_name": "Goldoni"}
        ).json()
        giulia = admin_client.post(
            "/api/family-members", json={"first_name": "Giulia", "last_name": "Rossi"}
        ).json()
        for member in (andrea, giulia):
            admin_client.post("/api/tax-years", json={"member_id": member["id"], "year": 2026})

        user = _user(admin_client, "andrea@casa.lan")
        for scope in ("member", "tax"):
            admin_client.post(
                "/api/auth/grants",
                json={
                    "user_id": user["id"],
                    "scope_type": scope,
                    "scope_id": andrea["id"],
                    "permissions": ["read", "export"],
                },
            )

        _login(admin_client, "andrea@casa.lan")
        assert admin_client.get(f"/api/tax/{andrea['id']}/2026").status_code == 200
        assert admin_client.get(f"/api/tax/{giulia['id']}/2026").status_code == 403

        visible = admin_client.get("/api/tax-years").json()
        assert {y["member_id"] for y in visible} == {andrea["id"]}


class TestFamilyMemberPrivacy:
    def test_tax_code_is_encrypted_and_access_is_audited(self, admin_client, db):
        member = admin_client.post(
            "/api/family-members",
            json={
                "first_name": "Andrea",
                "last_name": "Goldoni",
                "tax_code": "GLDNDR85M01F257X",
            },
        ).json()
        # Nelle liste compaiono solo le ultime quattro cifre.
        assert member["tax_code_hint"] == "257X"
        assert "tax_code" not in member

        from sqlalchemy import select

        from app.models.user import FamilyMember

        stored = db.scalar(select(FamilyMember).where(FamilyMember.id == member["id"]))
        assert "GLDNDR85M01F257X" not in (stored.tax_code_encrypted or "")

        revealed = admin_client.get(f"/api/family-members/{member['id']}/tax-code")
        assert revealed.status_code == 200
        assert revealed.json()["tax_code"] == "GLDNDR85M01F257X"

        audit = admin_client.get("/api/audit", params={"entity_type": "family_member"}).json()
        assert any("Codice fiscale consultato" in e["summary"] for e in audit["items"])

    def test_other_user_cannot_reveal_tax_code(self, admin_client):
        member = admin_client.post(
            "/api/family-members",
            json={
                "first_name": "Giulia",
                "last_name": "Rossi",
                "tax_code": "RSSGLI90A41F257Y",
            },
        ).json()
        _user(admin_client, "estraneo@casa.lan")
        _login(admin_client, "estraneo@casa.lan")

        response = admin_client.get(f"/api/family-members/{member['id']}/tax-code")
        assert response.status_code == 400
        assert "interessato" in response.json()["detail"]

    def test_invalid_tax_code_rejected(self, admin_client):
        response = admin_client.post(
            "/api/family-members",
            json={"first_name": "Test", "last_name": "Test", "tax_code": "TROPPOCORTO"},
        )
        assert response.status_code == 422


class TestAuditLog:
    def test_sensitive_values_are_never_stored(self, admin_client, sample_pdf):
        admin_client.post(
            "/api/documents/upload",
            files={"file": ("doc.pdf", sample_pdf, "application/pdf")},
            data={"metadata": json.dumps({"title": "Test audit"})},
        )
        entries = admin_client.get("/api/audit").json()["items"]
        serialised = json.dumps(entries)

        # Ne' password ne' contenuti di documento devono finire nel registro.
        assert "AdminPassword123" not in serialised
        assert "%PDF" not in serialised
        upload = next(e for e in entries if e["action"] == "upload")
        assert upload["summary"] == "Documento caricato: Test audit"
        assert upload["details"]["mime"] == "application/pdf"

    def test_failed_login_is_recorded(self, admin_client):
        admin_client.post("/api/auth/logout")
        admin_client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "Sbagliata123"},
        )
        admin_client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "AdminPassword123"},
        )
        entries = admin_client.get("/api/audit", params={"action": "login_failed"}).json()
        assert entries["total"] >= 1
        assert entries["items"][0]["success"] is False


class TestSystemAndIntegrity:
    def test_integrity_check_detects_missing_file(self, admin_client, sample_pdf, db):
        admin_client.post(
            "/api/documents/upload",
            files={"file": ("doc.pdf", sample_pdf, "application/pdf")},
            data={"metadata": json.dumps({"title": "Da verificare"})},
        )

        healthy = admin_client.post("/api/backups/verify").json()
        assert healthy["healthy"] is True
        assert healthy["total_blobs"] == 1
        assert healthy["missing_files"] == []

        # Simula la perdita di un file sul volume documenti.
        from sqlalchemy import select

        from app.models.document import FileBlob
        from app.services import storage

        blob = db.scalars(select(FileBlob)).first()
        storage.absolute_path(blob.relative_path).unlink()

        broken = admin_client.post("/api/backups/verify").json()
        assert broken["healthy"] is False
        assert len(broken["missing_files"]) == 1

    def test_deep_check_detects_corruption(self, admin_client, sample_pdf, db):
        admin_client.post(
            "/api/documents/upload",
            files={"file": ("doc.pdf", sample_pdf, "application/pdf")},
            data={"metadata": json.dumps({"title": "Integro", "data_class": "public_home"})},
        )

        from sqlalchemy import select

        from app.models.document import FileBlob
        from app.services import storage

        blob = db.scalars(select(FileBlob)).first()
        path = storage.absolute_path(blob.relative_path)
        path.write_bytes(b"contenuto alterato")

        report = admin_client.post("/api/backups/verify", params={"deep": True}).json()
        assert report["healthy"] is False
        assert len(report["corrupted_files"]) == 1

    def test_system_info_reports_warnings_and_fingerprint(self, admin_client):
        info = admin_client.get("/api/system/info").json()
        assert info["app"]["name"] == "CiCasa"
        assert info["features"]["encryption_at_rest"] is True
        assert len(info["security"]["master_key_fingerprint"]) == 16
        assert isinstance(info["security"]["warnings"], list)

    def test_manual_job_execution(self, admin_client):
        response = admin_client.post("/api/system/jobs/reminders/run")
        assert response.status_code == 200
        assert response.json()["success"] is True

        runs = admin_client.get("/api/system/jobs").json()
        assert runs[0]["job_name"] == "reminders"
        assert runs[0]["status"] == "success"

        assert admin_client.post("/api/system/jobs/inesistente/run").status_code == 400


class TestNotifications:
    def test_reminder_job_creates_in_app_notification(self, admin_client):
        """Il job giornaliero genera i promemoria per gli anticipi configurati."""
        admin_client.post(
            "/api/deadlines",
            json={
                "title": "Scade fra 7 giorni",
                "due_date": (date.today() + timedelta(days=7)).isoformat(),
                "reminder_offsets": [30, 7, 1],
            },
        )
        assert admin_client.post("/api/system/jobs/reminders/run").json()["affected"] == 1

        notifications = admin_client.get("/api/notifications").json()
        assert notifications["total"] == 1
        assert "Scade fra 7 giorni" in notifications["items"][0]["title"]
        assert admin_client.get("/api/notifications/unread-count").json()["unread"] == 1

    def test_reminders_are_not_duplicated(self, admin_client):
        admin_client.post(
            "/api/deadlines",
            json={
                "title": "Promemoria unico",
                "due_date": (date.today() + timedelta(days=1)).isoformat(),
                "reminder_offsets": [1],
            },
        )
        admin_client.post("/api/system/jobs/reminders/run")
        admin_client.post("/api/system/jobs/reminders/run")
        assert admin_client.get("/api/notifications").json()["total"] == 1

    def test_mark_all_read(self, admin_client):
        admin_client.post(
            "/api/deadlines",
            json={
                "title": "Da leggere",
                "due_date": (date.today() + timedelta(days=1)).isoformat(),
                "reminder_offsets": [1],
            },
        )
        admin_client.post("/api/system/jobs/reminders/run")

        assert admin_client.post("/api/notifications/read-all").json()["affected"] == 1
        assert admin_client.get("/api/notifications/unread-count").json()["unread"] == 0

    def test_cannot_enable_unconfigured_channel(self, admin_client):
        response = admin_client.patch(
            "/api/notifications/preferences", json={"email_enabled": True}
        )
        assert response.status_code == 400
        assert "SMTP_ENABLED" in response.json()["detail"]
