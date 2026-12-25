"""Save invoices and their original files in Supabase.

Clear all saved invoices (for a fresh demo):  python store.py --reset
"""
import mimetypes
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from schema import Invoice
from validation import Result

load_dotenv(Path(__file__).with_name(".env"))
BUCKET = "invoices"
_db = None


def db():
    global _db
    if _db is None:
        _db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    return _db


def _key(row: dict) -> tuple[str, str]:
    return (row.get("vendor_name") or "").strip().lower(), (row.get("invoice_number") or "").strip().lower()


def existing_keys(exclude_id: str | None = None) -> set[tuple[str, str]]:
    """(vendor, invoice number) of every saved invoice, for the duplicate check.
    Rejected invoices don't count, and exclude_id leaves out the invoice being edited."""
    rows = db().table("invoices").select("id,vendor_name,invoice_number,status").execute().data
    return {_key(r) for r in rows if r["id"] != exclude_id and r["status"] != "rejected"}


def save(inv: Invoice, result: Result, file: Path, name: str | None = None,
         source: str = "upload", sender: str | None = None) -> dict:
    """Upload the original file, then save the extracted data and check results. Returns the saved row."""
    name = name or file.name
    file_path = f"{uuid.uuid4()}{Path(name).suffix.lower()}"
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    db().storage.from_(BUCKET).upload(file_path, file.read_bytes(), {"content-type": content_type})
    return db().table("invoices").insert({
        **inv.model_dump(), "status": result.status, "issues": result.issues,
        "file_name": name, "file_path": file_path, "source": source, "sender": sender,
    }).execute().data[0]


def get(invoice_id: str) -> dict | None:
    rows = db().table("invoices").select("*").eq("id", invoice_id).execute().data
    return rows[0] if rows else None


def list_invoices(status: str | None = None) -> list[dict]:
    query = db().table("invoices").select("*").order("created_at", desc=True)
    if status:
        query = query.eq("status", status)
    return query.execute().data


def update(invoice_id: str, fields: dict) -> dict:
    return db().table("invoices").update(fields).eq("id", invoice_id).execute().data[0]


def file_url(file_path: str) -> str:
    """A link to the original file that works for 1 hour (the storage itself stays private)."""
    return db().storage.from_(BUCKET).create_signed_url(file_path, 3600)["signedURL"]


def download(file_path: str) -> bytes:
    return db().storage.from_(BUCKET).download(file_path)


def mark_synced(invoice_id: str) -> None:
    update(invoice_id, {"sheet_synced": True})


if __name__ == "__main__" and "--reset" in sys.argv:
    db().table("invoices").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()
    print("All saved invoices deleted.")
