"""Read, check and save invoices end to end.

Every invoice is saved in Supabase (data + original file). Approved ones are also added to Google Sheets.
Run on every sample:  python process.py
Or on chosen files:   python process.py samples\\invoice_1001_brightline.pdf
"""
import sys
from pathlib import Path

import sheets
import store
from extractor import extract
from validation import key, validate

if __name__ == "__main__":
    files = [Path(f) for f in sys.argv[1:]] or sorted(Path(__file__).with_name("samples").iterdir())
    seen = store.existing_keys()
    approved = 0
    for f in files:
        inv = extract(f)
        result = validate(inv, seen)
        seen.add(key(inv))
        row = store.save(inv, result, f)
        if result.status == "approved":
            sheets.append(row)
            store.mark_synced(row["id"])
            approved += 1
        mark = "APPROVED -> Google Sheets" if result.status == "approved" else "NEEDS REVIEW"
        print(f"\n[{mark}] {f.name}: {inv.vendor_name} {inv.invoice_number}  ${inv.total:,.2f}")
        for issue in result.issues:
            print(f"   - {issue}")
    print(f"\n{approved} of {len(files)} invoices auto-approved and sent to Google Sheets, "
          f"{len(files) - approved} waiting for review. All saved in Supabase.")
