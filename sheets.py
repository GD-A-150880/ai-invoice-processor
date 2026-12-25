"""Add approved invoices to a Google Sheet, one row per invoice."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build

load_dotenv(Path(__file__).with_name(".env"))
HEADER = ["Vendor", "Invoice #", "Invoice date", "Due date", "Currency", "Subtotal", "Tax", "Total", "Status", "Saved ID"]
_api = None


def api():
    """Sign in with the Google service account: GOOGLE_KEY_JSON (contents, for servers) or GOOGLE_KEY_FILE (local file)."""
    global _api
    if _api is None:
        scopes = ["https://www.googleapis.com/auth/spreadsheets"]
        if os.getenv("GOOGLE_KEY_JSON"):
            creds = service_account.Credentials.from_service_account_info(json.loads(os.environ["GOOGLE_KEY_JSON"]), scopes=scopes)
        else:
            creds = service_account.Credentials.from_service_account_file(os.getenv("GOOGLE_KEY_FILE", "google-key.json"), scopes=scopes)
        _api = build("sheets", "v4", credentials=creds, cache_discovery=False).spreadsheets()
    return _api


def append(row: dict) -> None:
    """row: a saved invoice from the database."""
    sheet_id = os.environ["GOOGLE_SHEET_ID"]
    existing = api().values().get(spreadsheetId=sheet_id, range="A1:A1").execute().get("values")
    if not existing:  # empty sheet: write the header first
        api().values().update(spreadsheetId=sheet_id, range="A1", valueInputOption="RAW", body={"values": [HEADER]}).execute()
    values = [row["vendor_name"], row["invoice_number"], row["invoice_date"], row["due_date"], row["currency"],
              row["subtotal"], row["tax"], row["total"], "Approved", row["id"]]
    api().values().append(spreadsheetId=sheet_id, range="A1", valueInputOption="USER_ENTERED",
                          insertDataOption="INSERT_ROWS", body={"values": [values]}).execute()
