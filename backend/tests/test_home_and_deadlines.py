"""Test dei moduli Casa, utenze, condominio, inventario e scadenziario."""

from __future__ import annotations

from datetime import date, timedelta


def _create_property(client, name="Casa Modena", **extra):
    payload = {"name": name, "property_type": "primary", "city": "Modena", **extra}
    response = client.post("/api/properties", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


class TestProperties:
    def test_create_and_read(self, admin_client):
        created = _create_property(admin_client, street="Via Emilia 42", postal_code="41121")
        assert created["full_address"] == "Via Emilia 42, 41121, Modena"

        detail = admin_client.get(f"/api/properties/{created['id']}").json()
        assert detail["device_count"] == 0
        assert detail["open_deadlines"] == 0

    def test_multi_property_isolation(self, admin_client, sample_pdf):
        """Criterio di accettazione: filtrare ogni documento per abitazione."""
        first = _create_property(admin_client, "Casa Modena")
        second = _create_property(admin_client, "Casa Mare")

        import json

        for prop, title in ((first, "Bolletta Modena"), (second, "Bolletta Mare")):
            admin_client.post(
                "/api/documents/upload",
                files={"file": (f"{title}.pdf", sample_pdf + title.encode(), "application/pdf")},
                data={"metadata": json.dumps({"title": title, "property_id": prop["id"]})},
            )

        result = admin_client.get("/api/documents", params={"property_id": first["id"]})
        assert result.json()["total"] == 1
        assert result.json()["items"][0]["title"] == "Bolletta Modena"
        assert result.json()["items"][0]["property_name"] == "Casa Modena"

    def test_archive_property(self, admin_client):
        created = _create_property(admin_client)
        assert admin_client.delete(f"/api/properties/{created['id']}").status_code == 200
        assert admin_client.get("/api/properties").json() == []
        assert (
            len(admin_client.get("/api/properties", params={"include_archived": True}).json()) == 1
        )


class TestUtilityBills:
    def test_bill_creates_payment_deadline(self, admin_client):
        """Criterio di accettazione: una rata genera una scadenza visibile."""
        prop = _create_property(admin_client)
        due = date.today() + timedelta(days=10)

        bill = admin_client.post(
            "/api/utility-bills",
            json={
                "property_id": prop["id"],
                "utility_type": "electricity",
                "supplier": "Enel Energia",
                "amount": "128.40",
                "due_date": due.isoformat(),
                "period_start": (date.today() - timedelta(days=60)).isoformat(),
                "period_end": (date.today() - timedelta(days=30)).isoformat(),
                "consumption": "285.5",
                "consumption_unit": "kWh",
            },
        )
        assert bill.status_code == 201, bill.text

        deadlines = admin_client.get("/api/deadlines", params={"source_type": "utility"}).json()
        assert deadlines["total"] == 1
        item = deadlines["items"][0]
        assert item["due_date"] == due.isoformat()
        assert "Enel Energia" in item["title"]
        assert item["amount"] == "128.40"
        assert item["auto_generated"] is True

    def test_paying_bill_removes_deadline(self, admin_client):
        prop = _create_property(admin_client)
        bill = admin_client.post(
            "/api/utility-bills",
            json={
                "property_id": prop["id"],
                "utility_type": "gas",
                "amount": "96.10",
                "due_date": (date.today() + timedelta(days=5)).isoformat(),
            },
        ).json()

        assert (
            admin_client.get("/api/deadlines", params={"source_type": "utility"}).json()["total"]
            == 1
        )

        admin_client.patch(f"/api/utility-bills/{bill['id']}", json={"payment_status": "paid"})

        assert (
            admin_client.get("/api/deadlines", params={"source_type": "utility"}).json()["total"]
            == 0
        )
        # La data di pagamento viene registrata automaticamente.
        assert admin_client.get(f"/api/utility-bills/{bill['id']}").json()["paid_at"] is not None

    def test_period_validation(self, admin_client):
        prop = _create_property(admin_client)
        response = admin_client.post(
            "/api/utility-bills",
            json={
                "property_id": prop["id"],
                "amount": "10.00",
                "period_start": "2026-03-01",
                "period_end": "2026-01-01",
            },
        )
        assert response.status_code == 422

    def test_utilities_dashboard(self, admin_client):
        prop = _create_property(admin_client)
        today = date.today()
        for index, amount in enumerate(["100.00", "110.00", "105.00"]):
            month_start = (today.replace(day=1) - timedelta(days=31 * index)).replace(day=1)
            admin_client.post(
                "/api/utility-bills",
                json={
                    "property_id": prop["id"],
                    "utility_type": "electricity",
                    "supplier": "Enel",
                    "amount": amount,
                    "period_start": month_start.isoformat(),
                },
            )

        response = admin_client.get("/api/analytics/utilities", params={"months": 6})
        assert response.status_code == 200
        data = response.json()
        assert data["total_amount"] == "315.00"
        assert len(data["by_utility_type"]) == 1
        assert data["by_utility_type"][0]["key"] == "electricity"
        assert data["by_property"][0]["label"] == "Casa Modena"


class TestCondo:
    def test_installment_and_assembly_deadlines(self, admin_client):
        prop = _create_property(admin_client)
        due = date.today() + timedelta(days=20)
        event = date.today() + timedelta(days=45)

        item = admin_client.post(
            "/api/condo-items",
            json={
                "property_id": prop["id"],
                "item_type": "installment",
                "title": "Rata primo trimestre",
                "amount": "350.00",
                "due_date": due.isoformat(),
                "event_date": event.isoformat(),
            },
        )
        assert item.status_code == 201

        deadlines = admin_client.get("/api/deadlines", params={"source_type": "condo"}).json()
        # Una voce con rata e assemblea genera due scadenze distinte.
        assert deadlines["total"] == 2
        titles = {d["title"] for d in deadlines["items"]}
        assert any("Rata condominiale" in t for t in titles)
        assert any("Assemblea" in t for t in titles)


class TestDevices:
    def test_warranty_computed_from_purchase(self, admin_client):
        prop = _create_property(admin_client)
        purchase = date.today() - timedelta(days=30)

        device = admin_client.post(
            "/api/devices",
            json={
                "property_id": prop["id"],
                "name": "Lavatrice Bosch",
                "category": "washing_machine",
                "room": "Lavanderia",
                "purchase_date": purchase.isoformat(),
                "warranty_months": 24,
                "purchase_price": "649.00",
            },
        )
        assert device.status_code == 201, device.text
        expected = purchase.replace(year=purchase.year + 2)
        assert device.json()["warranty_expires_at"] == expected.isoformat()

    def test_warranty_creates_deadline(self, admin_client):
        """Criterio di accettazione: una garanzia genera una scadenza."""
        prop = _create_property(admin_client)
        expiry = date.today() + timedelta(days=45)

        admin_client.post(
            "/api/devices",
            json={
                "property_id": prop["id"],
                "name": "Caldaia Vaillant",
                "category": "boiler",
                "warranty_expires_at": expiry.isoformat(),
            },
        )

        deadlines = admin_client.get("/api/deadlines", params={"source_type": "device"}).json()
        assert deadlines["total"] == 1
        assert deadlines["items"][0]["due_date"] == expiry.isoformat()
        assert "Caldaia Vaillant" in deadlines["items"][0]["title"]
        # A 45 giorni la severita' resta informativa: passa ad "attenzione"
        # entro 30 giorni e a "urgente" entro 7 (vedi computed_severity).
        assert deadlines["items"][0]["effective_severity"] == "info"
        assert deadlines["items"][0]["days_left"] == 45

    def test_disposal_clears_deadlines(self, admin_client):
        prop = _create_property(admin_client)
        device = admin_client.post(
            "/api/devices",
            json={
                "property_id": prop["id"],
                "name": "TV vecchia",
                "category": "tv",
                "warranty_expires_at": (date.today() + timedelta(days=100)).isoformat(),
            },
        ).json()

        assert (
            admin_client.get("/api/deadlines", params={"source_type": "device"}).json()["total"]
            == 1
        )
        admin_client.delete(f"/api/devices/{device['id']}")
        assert (
            admin_client.get("/api/deadlines", params={"source_type": "device"}).json()["total"]
            == 0
        )

    def test_recurring_maintenance_schedules_next(self, admin_client):
        prop = _create_property(admin_client)
        device = admin_client.post(
            "/api/devices",
            json={"property_id": prop["id"], "name": "Caldaia", "category": "boiler"},
        ).json()

        maintenance = admin_client.post(
            f"/api/devices/{device['id']}/maintenances",
            json={
                "title": "Revisione annuale",
                "scheduled_for": date.today().isoformat(),
                "recurrence_months": 12,
            },
        ).json()

        admin_client.patch(
            f"/api/maintenances/{maintenance['id']}",
            json={"status": "done", "performed_at": date.today().isoformat()},
        )

        all_records = admin_client.get(f"/api/devices/{device['id']}/maintenances").json()
        assert len(all_records) == 2
        planned = [m for m in all_records if m["status"] == "planned"]
        assert len(planned) == 1
        assert planned[0]["scheduled_for"] > date.today().isoformat()

    def test_search_by_warranty_expiring(self, admin_client):
        prop = _create_property(admin_client)
        for name, days in (("In scadenza", 20), ("Lontana", 500)):
            admin_client.post(
                "/api/devices",
                json={
                    "property_id": prop["id"],
                    "name": name,
                    "category": "other",
                    "warranty_expires_at": (date.today() + timedelta(days=days)).isoformat(),
                },
            )
        response = admin_client.get("/api/devices", params={"warranty_expiring_days": 60})
        assert response.json()["total"] == 1
        assert response.json()["items"][0]["name"] == "In scadenza"


class TestDeadlines:
    def test_calendar_buckets(self, admin_client):
        for days in (-5, 10, 45, 80, 200):
            admin_client.post(
                "/api/deadlines",
                json={
                    "title": f"Scadenza {days}",
                    "due_date": (date.today() + timedelta(days=days)).isoformat(),
                },
            )

        calendar = admin_client.get("/api/deadlines/calendar").json()
        assert len(calendar["overdue"]) == 1
        counts = {b["label"]: b["count"] for b in calendar["buckets"]}
        assert counts["Entro 30 giorni"] == 1
        assert counts["Entro 60 giorni"] == 1
        assert counts["Entro 90 giorni"] == 1
        assert counts["Oltre 90 giorni"] == 1
        assert calendar["total_open"] == 5

    def test_severity_escalates_near_due_date(self, admin_client):
        urgent = admin_client.post(
            "/api/deadlines",
            json={
                "title": "Fra tre giorni",
                "due_date": (date.today() + timedelta(days=3)).isoformat(),
                "severity": "info",
            },
        ).json()
        assert urgent["effective_severity"] == "urgent"

        distant = admin_client.post(
            "/api/deadlines",
            json={
                "title": "Fra sei mesi",
                "due_date": (date.today() + timedelta(days=180)).isoformat(),
                "severity": "info",
            },
        ).json()
        assert distant["effective_severity"] == "info"

    def test_complete_recurring_creates_next(self, admin_client):
        created = admin_client.post(
            "/api/deadlines",
            json={
                "title": "Bollo auto",
                "due_date": date.today().isoformat(),
                "recurrence": "annual",
            },
        ).json()

        admin_client.post(f"/api/deadlines/{created['id']}/complete")

        listing = admin_client.get("/api/deadlines", params={"status": "open"}).json()
        assert listing["total"] == 1
        next_year = date.today().replace(year=date.today().year + 1)
        assert listing["items"][0]["due_date"] == next_year.isoformat()

    def test_postpone(self, admin_client):
        created = admin_client.post(
            "/api/deadlines",
            json={"title": "Da rinviare", "due_date": date.today().isoformat()},
        ).json()
        new_date = date.today() + timedelta(days=15)

        response = admin_client.post(
            f"/api/deadlines/{created['id']}/postpone",
            json={"new_date": new_date.isoformat(), "reason": "In attesa di documenti"},
        )
        assert response.status_code == 200
        assert response.json()["due_date"] == new_date.isoformat()
        assert "In attesa di documenti" in response.json()["description"]

    def test_cannot_postpone_backwards(self, admin_client):
        created = admin_client.post(
            "/api/deadlines",
            json={"title": "Test", "due_date": date.today().isoformat()},
        ).json()
        response = admin_client.post(
            f"/api/deadlines/{created['id']}/postpone",
            json={"new_date": (date.today() - timedelta(days=1)).isoformat()},
        )
        assert response.status_code == 400

    def test_auto_deadline_date_is_protected(self, admin_client):
        """La data di una scadenza automatica si cambia dall'origine, non qui."""
        prop = _create_property(admin_client)
        admin_client.post(
            "/api/utility-bills",
            json={
                "property_id": prop["id"],
                "amount": "50.00",
                "due_date": (date.today() + timedelta(days=10)).isoformat(),
            },
        )
        deadline = admin_client.get("/api/deadlines", params={"source_type": "utility"}).json()[
            "items"
        ][0]

        response = admin_client.patch(
            f"/api/deadlines/{deadline['id']}", json={"due_date": "2030-01-01"}
        )
        assert response.status_code == 400
        assert "automaticamente" in response.json()["detail"]

        # Priorita' e assegnatario restano modificabili.
        assert (
            admin_client.patch(
                f"/api/deadlines/{deadline['id']}", json={"severity": "urgent"}
            ).status_code
            == 200
        )

    def test_reminder_offsets_are_validated(self, admin_client):
        response = admin_client.post(
            "/api/deadlines",
            json={
                "title": "Offset strani",
                "due_date": date.today().isoformat(),
                "reminder_offsets": [45, 3],
            },
        )
        assert response.status_code == 422
        assert "Anticipi non ammessi" in response.json()["detail"]


class TestHomeDashboard:
    def test_overview_aggregates_everything(self, admin_client, sample_pdf):
        import json

        prop = _create_property(admin_client)
        admin_client.post(
            "/api/utility-bills",
            json={
                "property_id": prop["id"],
                "utility_type": "electricity",
                "supplier": "Enel",
                "amount": "120.00",
                "period_start": date.today().replace(day=1).isoformat(),
                "due_date": (date.today() + timedelta(days=8)).isoformat(),
            },
        )
        admin_client.post(
            "/api/devices",
            json={
                "property_id": prop["id"],
                "name": "Frigo",
                "category": "fridge",
                "warranty_expires_at": (date.today() + timedelta(days=50)).isoformat(),
            },
        )
        admin_client.post(
            "/api/documents/upload",
            files={"file": ("doc.pdf", sample_pdf, "application/pdf")},
            data={"metadata": json.dumps({"title": "Documento recente"})},
        )

        overview = admin_client.get("/api/analytics/overview").json()
        assert len(overview["stats"]) == 4
        assert overview["unpaid_bills_count"] == 1
        assert overview["unpaid_bills_amount"] == "120.00"
        assert overview["utilities_current_month"] == "120.00"
        assert len(overview["deadlines_30"]) == 1
        assert len(overview["expiring_warranties"]) == 1
        assert overview["recent_documents"][0]["title"] == "Documento recente"
