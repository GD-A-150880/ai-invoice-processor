"""Web app: upload invoices, review flagged ones, and see the dashboard.

Run locally:  uvicorn server:app --reload   then open http://127.0.0.1:8000
"""
import base64
import hashlib
import hmac
import os
import secrets
import tempfile
from pathlib import Path

from fastapi import FastAPI, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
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
OPEN_PATHS = {"/health", "/api/intake", "/login"}  # intake has its own API key
COOKIE = "invoice_session"
LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in · AI Invoice Processor</title><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0f172a;font-family:Inter,system-ui,sans-serif}
form{background:#fff;border-radius:16px;padding:32px;width:320px;box-shadow:0 20px 50px rgba(0,0,0,.3)}
h1{font-size:20px;margin:0 0 4px;color:#0f172a}p{color:#64748b;margin:0 0 20px;font-size:14px}
input{width:100%;box-sizing:border-box;font:inherit;padding:10px 12px;border:1px solid #e5e7eb;border-radius:8px;margin-bottom:12px}
button{width:100%;font:inherit;font-weight:600;padding:10px;border:0;border-radius:8px;background:#4f46e5;color:#fff;cursor:pointer}
.err{color:#dc2626;font-size:13px;margin-bottom:10px}</style></head><body>
<form method="post" action="/login"><h1>🧾 AI Invoice Processor</h1><p>Enter the password to continue.</p>{error}
<input type="password" name="password" placeholder="Password" autofocus required><button>Sign in</button></form></body></html>"""


def _session_token(password: str) -> str:
    """The cookie value: proves the password was entered, without storing the password itself."""
    return hmac.new(password.encode(), b"invoice-session", hashlib.sha256).hexdigest()


def _login_page(error: str = "", status: int = 401) -> HTMLResponse:
    return HTMLResponse(LOGIN_PAGE.replace("{error}", f'<div class="err">{error}</div>' if error else ""), status)


@app.middleware("http")
async def password(request: Request, call_next):
    """When APP_PASSWORD is set (online), every page and API call needs the login cookie
    (or a Basic auth header, for scripts). AWS rewrites the browser login prompt header, so we use a login page."""
    expected = os.getenv("APP_PASSWORD")
    if expected and request.url.path not in OPEN_PATHS:
        ok = secrets.compare_digest(request.cookies.get(COOKIE, ""), _session_token(expected))
        auth = request.headers.get("authorization", "")
        if not ok and auth.startswith("Basic "):
            given = base64.b64decode(auth[6:]).decode(errors="ignore").partition(":")[2]
            ok = secrets.compare_digest(given, expected)
        if not ok:
            if request.url.path.startswith("/api/"):
                return JSONResponse({"detail": "Login required"}, 401)
            return _login_page()
    return await call_next(request)


@app.post("/login")
def login(request: Request, password: str = Form("")):
    expected = os.getenv("APP_PASSWORD")
    if not expected or not secrets.compare_digest(password, expected):
        return _login_page("Wrong password, try again.")
    response = RedirectResponse("/", status_code=303)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, _session_token(expected), max_age=7 * 24 * 3600, httponly=True, secure=secure, samesite="lax")
    return response


@app.get("/logout")
def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(COOKIE)
    return response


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
