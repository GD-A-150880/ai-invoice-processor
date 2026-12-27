"""Web app: upload invoices, review flagged ones, and see the dashboard.

Run locally:  uvicorn server:app --reload   then open http://127.0.0.1:8000
"""
import base64
import os
import secrets
import tempfile
from pathlib import Path

from fastapi import FastAPI, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

import sheets
import store
from extractor import to_images
from pipeline import process_file
from schema import Invoice
from validation import validate

app = FastAPI(title="AI Invoice Processor")
STATIC = Path(__file__).with_name("static")
ALLOWED = {".pdf", ".png", ".jpg", ".jpeg"}
MAX_BYTES = int(float(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024)  # Lambda URLs cap requests near 6 MB, so set 4 there
MINUTES_SAVED_PER_INVOICE = 4  # rough time to type one invoice in by hand
OPEN_PATHS = {"/health", "/api/intake"}  # intake has its own API key


@app.middleware("http")
async def password(request: Request, call_next):
    """When APP_PASSWORD is set (online), the browser asks for it before showing anything."""
    expected = os.getenv("APP_PASSWORD")
    if expected and request.url.path not in OPEN_PATHS:
        given = ""
        auth = request.headers.get("authorization", "")
        if auth.startswith("Basic "):
            given = base64.b64decode(auth[6:]).decode(errors="ignore").partition(":")[2]
        if not secrets.compare_digest(given, expected):
            return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="AI Invoice Processor"'})
    return await call_next(request)


def _process_upload(file: UploadFile, source: str = "upload", sender: str | None = None) -> dict:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, "Please upload a PDF, PNG or JPG file.")
    data = file.file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"File is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"upload{suffix}"
        path.write_bytes(data)
        try:
            return process_file(path, file.filename, source, sender)
        except Exception as err:  # show the reason in the app instead of a blank failure
            raise HTTPException(502, f"Could not process this invoice: {err}") from err


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.post("/api/upload")
def upload(file: UploadFile):
    return _process_upload(file)


@app.post("/api/intake")
def intake(file: UploadFile, sender: str | None = Form(None), x_api_key: str = Header("")):
    """For Make.com (or any automation): send an emailed invoice here with the secret key."""
    expected = os.getenv("INTAKE_API_KEY")
    if not expected or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(401, "Wrong or missing API key.")
    return _process_upload(file, "email", sender)


@app.get("/api/invoices")
def invoices(status: str | None = None):
    return store.list_invoices(status)


@app.get("/api/invoices/{invoice_id}")
def invoice(invoice_id: str):
    row = store.get(invoice_id)
    if not row:
        raise HTTPException(404, "Invoice not found.")
    return {**row, "file_url": store.file_url(row["file_path"])}


@app.get("/api/invoices/{invoice_id}/preview.png")
def preview(invoice_id: str):
    """First page as an image, so the preview looks the same in every browser."""
    row = store.get(invoice_id)
    if not row:
        raise HTTPException(404, "Invoice not found.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"file{Path(row['file_path']).suffix}"
        path.write_bytes(store.download(row["file_path"]))
        return Response(to_images(path)[0], media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


class Approval(BaseModel):
    invoice: Invoice
    force: bool = False  # True when the person has seen the remaining issues and approves anyway


@app.post("/api/invoices/{invoice_id}/approve")
def approve(invoice_id: str, body: Approval):
    row = store.get(invoice_id)
    if not row:
        raise HTTPException(404, "Invoice not found.")
    result = validate(body.invoice, store.existing_keys(exclude_id=invoice_id))
    if result.issues and not body.force:
        raise HTTPException(409, {"issues": result.issues})
    fields = body.invoice.model_dump() | {"uncertain_fields": []}
    row = store.update(invoice_id, {**fields, "status": "approved", "issues": result.issues, "reviewed": True})
    if not row["sheet_synced"]:
        sheets.append(row)
        row = store.update(invoice_id, {"sheet_synced": True})
    return row


@app.post("/api/invoices/{invoice_id}/reject")
def reject(invoice_id: str):
    if not store.get(invoice_id):
        raise HTTPException(404, "Invoice not found.")
    return store.update(invoice_id, {"status": "rejected", "reviewed": True})


@app.get("/api/stats")
def stats():
    rows = store.list_invoices()
    approved = [r for r in rows if r["status"] == "approved"]
    auto = [r for r in approved if not r.get("reviewed")]
    return {
        "total": len(rows),
        "approved": len(approved),
        "needs_review": sum(r["status"] == "needs_review" for r in rows),
        "rejected": sum(r["status"] == "rejected" for r in rows),
        "auto_approved_pct": round(100 * len(auto) / len(rows)) if rows else 0,
        "approved_amount": round(sum(float(r["total"] or 0) for r in approved), 2),
        "minutes_saved": len(rows) * MINUTES_SAVED_PER_INVOICE,
    }


@app.get("/health")
def health():
    return {"status": "ok"}
