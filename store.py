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


def existing_keys() -> set[tuple[str, str]]:
    """(vendor, invoice number) of every invoice already saved, for the duplicate check."""
    rows = db().table("invoices").select("vendor_name,invoice_number").execute().data
    return {((r["vendor_name"] or "").strip().lower(), (r["invoice_number"] or "").strip().lower()) for r in rows}


def save(inv: Invoice, result: Result, file: Path) -> dict:
    """Upload the original file, then save the extracted data and check results. Returns the saved row."""
    file_path = f"{uuid.uuid4()}{file.suffix.lower()}"
    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    db().storage.from_(BUCKET).upload(file_path, file.read_bytes(), {"content-type": content_type})
    return db().table("invoices").insert({
        **inv.model_dump(),
        "status": result.status,
        "issues": result.issues,
        "file_name": file.name,
        "file_path": file_path,
    }).execute().data[0]


def mark_synced(invoice_id: str) -> None:
    db().table("invoices").update({"sheet_synced": True}).eq("id", invoice_id).execute()


if __name__ == "__main__" and "--reset" in sys.argv:
    db().table("invoices").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()
    print("All saved invoices deleted.")
