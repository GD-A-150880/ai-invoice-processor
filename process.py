"""Process invoice files from the command line (the web app does the same thing).

Run on every sample:  python process.py
Or on chosen files:   python process.py samples\\invoice_1001_brightline.pdf
"""
import sys
from pathlib import Path

from pipeline import process_file

if __name__ == "__main__":
    files = [Path(f) for f in sys.argv[1:]] or sorted(Path(__file__).with_name("samples").iterdir())
    approved = 0
    for f in files:
        row = process_file(f)
        ok = row["status"] == "approved"
        approved += ok
        print(f"\n[{'APPROVED -> Google Sheets' if ok else 'NEEDS REVIEW'}] {f.name}: "
              f"{row['vendor_name']} {row['invoice_number']}  ${row['total']:,.2f}")
        for issue in row["issues"]:
            print(f"   - {issue}")
    print(f"\n{approved} of {len(files)} invoices auto-approved and sent to Google Sheets, "
          f"{len(files) - approved} waiting for review. All saved in Supabase.")
