"""One invoice from file to saved record: AI extraction, checks, Supabase, and Google Sheets if approved."""
from pathlib import Path

import sheets
import store
from extractor import extract
from validation import validate


def process_file(path: Path, name: str | None = None, source: str = "upload", sender: str | None = None) -> dict:
    inv = extract(path)
    result = validate(inv, store.existing_keys())
    row = store.save(inv, result, path, name, source, sender)
    if result.status == "approved":
        sheets.append(row)
        store.mark_synced(row["id"])
        row["sheet_synced"] = True
    return row
