"""Read and check invoices end to end: AI extraction, then validation.

Run on every sample:  python process.py
Or on chosen files:   python process.py samples\\invoice_1001_brightline.pdf
"""
import sys
from pathlib import Path

from extractor import extract
from validation import key, validate

if __name__ == "__main__":
    files = sys.argv[1:] or sorted(str(p) for p in Path(__file__).with_name("samples").iterdir())
    seen = set()  # ponytail: duplicates checked within this run; the database takes over in the next step
    approved = 0
    for f in files:
        inv = extract(f)
        result = validate(inv, seen)
        seen.add(key(inv))
        mark = "APPROVED" if result.status == "approved" else "NEEDS REVIEW"
        approved += result.status == "approved"
        print(f"\n[{mark}] {Path(f).name}: {inv.vendor_name} {inv.invoice_number}  ${inv.total:,.2f}")
        for issue in result.issues:
            print(f"   - {issue}")
    print(f"\n{approved} of {len(files)} invoices auto-approved, {len(files) - approved} need review.")
