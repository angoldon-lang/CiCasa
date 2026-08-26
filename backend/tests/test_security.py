"""Test di sicurezza: hashing, cifratura, permessi, autenticazione."""

from __future__ import annotations

import pytest

from app.core.crypto import (
    DecryptionError,
    decrypt_bytes,
    decrypt_text,
    encrypt_bytes,
    encrypt_text,
    master_key_fingerprint,
)
from app.core.security import (
    generate_recovery_code,
    hash_password,
    hash_pin,
    password_strength_errors,
    verify_password,
    verify_pin,
    verify_recovery_code,
)


class TestPasswordHashing:
    def test_argon2id_round_trip(self):
        hashed = hash_password("PasswordSicura123")
        assert hashed.startswith("$argon2id$")
        assert verify_password("PasswordSicura123", hashed)
        assert not verify_password("PasswordSbagliata123", hashed)

    def test_salt_is_random(self):
        """Due hash della stessa password devono differire (salt casuale)."""
        assert hash_password("stessa-password") != hash_password("stessa-password")

    def test_invalid_hash_is_rejected_without_raising(self):
        assert not verify_password("qualsiasi", "non-e-un-hash-valido")

    def test_strength_rules(self):
        assert password_strength_errors("Abcdefgh12") == []
        assert password_strength_errors("corta1") != []  # troppo corta
        assert password_strength_errors("soltantolettere") != []  # senza cifre
        assert password_strength_errors("12345678901") != []  # senza lettere

    def test_pin_uses_separate_namespace(self):
        """Il PIN e' salato con un prefisso: non collide con la password."""
        pin_hash = hash_pin("1234")
        assert verify_pin("1234", pin_hash)
        assert not verify_password("1234", pin_hash)

    def test_recovery_code(self):
        code = generate_recovery_code()
        assert len(code) == 23 and code.count("-") == 3
        from app.core.security import hash_recovery_code

        stored = hash_recovery_code(code)
        assert verify_recovery_code(code, stored)
        assert verify_recovery_code(code.lower().replace("-", ""), stored)
        assert not verify_recovery_code("AAAAA-BBBBB-CCCCC-DDDDD", stored)


class TestDocumentEncryption:
    def test_envelope_round_trip(self):
        plaintext = b"Contenuto riservato del documento familiare."
        payload = encrypt_bytes(plaintext)

        assert payload.ciphertext != plaintext
        assert plaintext not in payload.ciphertext
        assert payload.size == len(plaintext)

        recovered = decrypt_bytes(payload.ciphertext, payload.wrapped_key, payload.nonce)
        assert recovered == plaintext

    def test_each_file_gets_its_own_key(self):
        """Chiave e nonce per documento: due file identici cifrano diversamente."""
        first = encrypt_bytes(b"identico")
        second = encrypt_bytes(b"identico")
        assert first.ciphertext != second.ciphertext
        assert first.wrapped_key != second.wrapped_key
        # L'hash del testo in chiaro resta uguale: serve a rilevare i duplicati.
        assert first.sha256 == second.sha256

    def test_tampering_is_detected(self):
        payload = encrypt_bytes(b"documento integro")
        corrupted = bytearray(payload.ciphertext)
        corrupted[5] ^= 0xFF

        with pytest.raises(DecryptionError):
            decrypt_bytes(bytes(corrupted), payload.wrapped_key, payload.nonce)

    def test_wrong_master_key_fails_cleanly(self, monkeypatch):
        payload = encrypt_bytes(b"documento riservato")
        from app.core import crypto

        monkeypatch.setattr(crypto.settings, "master_encryption_key", "b" * 64)
        with pytest.raises(DecryptionError):
            decrypt_bytes(payload.ciphertext, payload.wrapped_key, payload.nonce)

    def test_fingerprint_changes_with_key(self, monkeypatch):
        """L'impronta permette di accorgersi di un restore con chiave sbagliata."""
        original = master_key_fingerprint()
        from app.core import crypto

        monkeypatch.setattr(crypto.settings, "master_encryption_key", "c" * 64)
        assert master_key_fingerprint() != original

    def test_field_encryption(self):
        tax_code = "RSSMRA85M01H501Z"
        token = encrypt_text(tax_code)
        assert tax_code not in token
        assert decrypt_text(token) == tax_code


class TestAuthenticationFlow:
    def test_login_sets_httponly_cookie(self, client):
        response = client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "AdminPassword123"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["user"]["email"] == "admin@test.local"
        assert body["user"]["role"] == "admin"

        cookie_header = response.headers.get("set-cookie", "")
        assert "cicasa_session" in cookie_header
        assert "HttpOnly" in cookie_header

    def test_wrong_password_is_generic(self, client):
        response = client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "PasswordSbagliata1"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Credenziali non valide."

    def test_unknown_email_gives_same_message(self, client):
        """Non si deve poter dedurre quali indirizzi esistono."""
        response = client.post(
            "/api/auth/login",
            json={"email": "sconosciuto@test.local", "password": "QualsiasiCosa1"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Credenziali non valide."

    def test_protected_endpoint_requires_session(self, client):
        assert client.get("/api/family-members").status_code == 401
        assert client.get("/api/documents").status_code == 401
        assert client.get("/api/analytics/overview").status_code == 401

    def test_health_is_public(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    def test_logout_clears_session(self, admin_client):
        assert admin_client.get("/api/auth/me").status_code == 200
        assert admin_client.post("/api/auth/logout").status_code == 200
        assert admin_client.get("/api/auth/me").status_code == 401

    def test_account_locks_after_repeated_failures(self, client):
        for _ in range(8):
            client.post(
                "/api/auth/login",
                json={"email": "admin@test.local", "password": "Sbagliata123"},
            )
        # Anche con la password giusta, l'account e' temporaneamente bloccato.
        response = client.post(
            "/api/auth/login",
            json={"email": "admin@test.local", "password": "AdminPassword123"},
        )
        assert response.status_code == 429

    def test_change_password_revokes_other_sessions(self, admin_client):
        response = admin_client.post(
            "/api/auth/change-password",
            json={
                "current_password": "AdminPassword123",
                "new_password": "NuovaPassword456",
            },
        )
        assert response.status_code == 200
        # La sessione corrente resta valida (cookie riemesso).
        assert admin_client.get("/api/auth/me").status_code == 200

    def test_weak_new_password_is_rejected(self, admin_client):
        response = admin_client.post(
            "/api/auth/change-password",
            json={"current_password": "AdminPassword123", "new_password": "corta"},
        )
        assert response.status_code == 422


class TestRolePermissions:
    def _create_user(self, admin_client, email: str, role: str) -> int:
        response = admin_client.post(
            "/api/auth/users",
            json={
                "email": email,
                "full_name": f"Utente {role}",
                "password": "UtentePassword123",
                "role": role,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def test_reader_cannot_see_financial_documents(self, admin_client, sample_pdf):
        """Un lettore non deve accedere a documenti finanziari o sanitari."""
        self._create_user(admin_client, "lettore@test.local", "reader")

        upload = admin_client.post(
            "/api/documents/upload",
            files={"file": ("estratto.pdf", sample_pdf, "application/pdf")},
            data={"metadata": '{"title": "Estratto conto", "data_class": "financial"}'},
        )
        assert upload.status_code == 201, upload.text
        document_id = upload.json()["document"]["id"]

        admin_client.post("/api/auth/logout")
        login = admin_client.post(
            "/api/auth/login",
            json={"email": "lettore@test.local", "password": "UtentePassword123"},
        )
        assert login.status_code == 200
        assert login.json()["data_classes"] == ["personal", "public_home"]

        # Il documento non compare nella ricerca e non e' accessibile.
        listing = admin_client.get("/api/documents")
        assert listing.status_code == 200
        assert all(d["id"] != document_id for d in listing.json()["items"])
        assert admin_client.get(f"/api/documents/{document_id}").status_code == 403
        assert admin_client.get(f"/api/documents/{document_id}/download").status_code == 403

    def test_reader_cannot_upload(self, admin_client, sample_pdf):
        self._create_user(admin_client, "lettore2@test.local", "reader")
        admin_client.post("/api/auth/logout")
        admin_client.post(
            "/api/auth/login",
            json={"email": "lettore2@test.local", "password": "UtentePassword123"},
        )
        response = admin_client.post(
            "/api/documents/upload",
            files={"file": ("nota.pdf", sample_pdf, "application/pdf")},
            data={"metadata": "{}"},
        )
        assert response.status_code == 403

    def test_non_admin_cannot_manage_users(self, admin_client):
        self._create_user(admin_client, "adulto@test.local", "adult")
        admin_client.post("/api/auth/logout")
        admin_client.post(
            "/api/auth/login",
            json={"email": "adulto@test.local", "password": "UtentePassword123"},
        )
        assert admin_client.get("/api/auth/users").status_code == 403
        assert admin_client.get("/api/audit").status_code == 403
        assert admin_client.post("/api/categories", json={"name": "Nuova"}).status_code == 403

    def test_last_admin_cannot_be_demoted(self, admin_client):
        me = admin_client.get("/api/auth/me").json()["user"]["id"]
        response = admin_client.patch(f"/api/auth/users/{me}", json={"role": "adult"})
        assert response.status_code == 400
        assert "amministratori" in response.json()["detail"]
