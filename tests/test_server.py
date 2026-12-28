"""Web app tests. The database, Google Sheets and AI are replaced with fakes, so nothing real is called."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import pipeline
import server
import store
from schema import Invoice, LineItem

ROWS = {}


def good_invoice(**changes):
    data = dict(vendor_name="GreenLeaf Cleaning Co.", vendor_email=None, invoice_number="GL-1", invoice_date="2026-12-09",
                due_date="2026-12-23", currency="USD",
                line_items=[LineItem(description="Deep clean", quantity=1, unit_price=450, amount=450)],
                subtotal=450, tax=0, total=450, uncertain_fields=[])
    data.update(changes)
    return Invoice(**data)


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    ROWS.clear()
    synced = []

    def save(inv, result, path, name=None, source="upload", sender=None):
        row = {**inv.model_dump(), "id": str(uuid.uuid4()), "status": result.status, "issues": result.issues,
               "file_name": name, "file_path": "x.pdf", "sheet_synced": False, "reviewed": False,
               "source": source, "sender": sender,
               "created_at": datetime.now(timezone.utc).isoformat()}
        ROWS[row["id"]] = row
        return dict(row)

    def update(i, fields):
        ROWS[i].update(fields)
        return dict(ROWS[i])

    monkeypatch.setattr(store, "save", save)
    monkeypatch.setattr(store, "update", update)
    monkeypatch.setattr(store, "mark_synced", lambda i: update(i, {"sheet_synced": True}))
    monkeypatch.setattr(store, "get", lambda i: dict(ROWS[i]) if i in ROWS else None)
    monkeypatch.setattr(store, "list_invoices", lambda status=None: [dict(r) for r in ROWS.values() if not status or r["status"] == status])
    monkeypatch.setattr(store, "existing_keys", lambda exclude_id=None: {
        (r["vendor_name"].lower(), r["invoice_number"].lower()) for r in ROWS.values() if r["id"] != exclude_id and r["status"] != "rejected"})
    monkeypatch.setattr(store, "file_url", lambda p: "https://example.com/file.pdf")
    monkeypatch.setattr(pipeline.sheets, "append", lambda row: synced.append(row["id"]))
    monkeypatch.setattr(server.sheets, "append", lambda row: synced.append(row["id"]))
    return synced


def upload(client, inv, name="invoice.pdf", monkeypatch=None):
    monkeypatch.setattr(pipeline, "extract", lambda path: inv)
    return client.post("/api/upload", files={"file": (name, b"%PDF-1.4 fake", "application/pdf")})


def test_good_invoice_is_approved_and_sent_to_sheets(monkeypatch, fakes):
    r = upload(TestClient(server.app), good_invoice(), monkeypatch=monkeypatch).json()
    assert r["status"] == "approved" and r["sheet_synced"] and fakes == [r["id"]]


def test_wrong_total_waits_for_review_then_fix_and_approve(monkeypatch, fakes):
    client = TestClient(server.app)
    r = upload(client, good_invoice(total=999), monkeypatch=monkeypatch).json()
    assert r["status"] == "needs_review" and fakes == []

    still_wrong = client.post(f"/api/invoices/{r['id']}/approve", json={"invoice": good_invoice(total=999).model_dump()})
    assert still_wrong.status_code == 409 and still_wrong.json()["detail"]["issues"]

    fixed = client.post(f"/api/invoices/{r['id']}/approve", json={"invoice": good_invoice().model_dump()}).json()
    assert fixed["status"] == "approved" and fixed["reviewed"] and fakes == [r["id"]]


def test_reject_and_stats(monkeypatch):
    client = TestClient(server.app)
    upload(client, good_invoice(), monkeypatch=monkeypatch)
    bad = upload(client, good_invoice(invoice_number="GL-2", total=1), monkeypatch=monkeypatch).json()
    client.post(f"/api/invoices/{bad['id']}/reject")
    s = client.get("/api/stats").json()
    assert s["total"] == 2 and s["approved"] == 1 and s["rejected"] == 1 and s["auto_approved_pct"] == 50


def test_wrong_file_type_is_refused():
    r = TestClient(server.app).post("/api/upload", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert r.status_code == 400


def test_email_intake_needs_the_api_key(monkeypatch):
    monkeypatch.setenv("INTAKE_API_KEY", "secret123")
    monkeypatch.setattr(pipeline, "extract", lambda path: good_invoice())
    client = TestClient(server.app)
    pdf = {"file": ("inv.pdf", b"%PDF-1.4 fake", "application/pdf")}
    assert client.post("/api/intake", files=pdf).status_code == 401
    assert client.post("/api/intake", files=pdf, headers={"x-api-key": "wrong"}).status_code == 401
    r = client.post("/api/intake", files=pdf, data={"sender": "billing@vendor.com"}, headers={"x-api-key": "secret123"}).json()
    assert r["source"] == "email" and r["sender"] == "billing@vendor.com"


def test_app_password_protects_pages_but_not_health(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "demo-pass")
    client = TestClient(server.app)
    assert client.get("/api/stats").status_code == 401
    assert "Sign in" in client.get("/").text  # a login page, not the app
    assert client.get("/api/stats", auth=("any", "demo-pass")).status_code == 200  # scripts can still use Basic auth
    assert client.get("/health").status_code == 200


def test_login_page_sets_a_session_cookie(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "demo-pass")
    client = TestClient(server.app)
    wrong = client.post("/login", data={"password": "nope"})
    assert wrong.status_code == 401 and "Wrong password" in wrong.text
    ok = client.post("/login", data={"password": "demo-pass"}, follow_redirects=False)
    assert ok.status_code == 303 and server.COOKIE in ok.cookies
    assert client.get("/api/stats").status_code == 200  # cookie now works
    client.get("/logout")
    assert client.get("/api/stats").status_code == 401
