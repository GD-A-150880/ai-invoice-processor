"""Checks every extracted invoice before it is saved. Any problem sends it to a person for review."""
from dataclasses import dataclass, field
from datetime import date

from schema import Invoice

TOLERANCE = 0.02  # cents of rounding are fine
REQUIRED = ["vendor_name", "invoice_number", "invoice_date", "total"]


@dataclass
class Result:
    status: str                      # "approved" or "needs_review"
    issues: list[str] = field(default_factory=list)


def _money(x: float) -> str:
    return f"${x:,.2f}"


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def validate(inv: Invoice, existing: set[tuple[str, str]] = frozenset()) -> Result:
    """existing: (vendor, invoice number) pairs already saved, to catch duplicates."""
    issues = []

    for name in REQUIRED:
        if getattr(inv, name) in (None, ""):
            issues.append(f"Missing {name.replace('_', ' ')}")

    for item in inv.line_items:
        expected = round(item.quantity * item.unit_price, 2)
        if abs(expected - item.amount) > TOLERANCE:
            issues.append(f"Line '{item.description}': {item.quantity:g} x {_money(item.unit_price)} = "
                          f"{_money(expected)}, but the invoice says {_money(item.amount)}")

    items_sum = round(sum(i.amount for i in inv.line_items), 2)
    if inv.subtotal is not None and abs(items_sum - inv.subtotal) > TOLERANCE:
        issues.append(f"Line items add up to {_money(items_sum)}, but the subtotal says {_money(inv.subtotal)}")

    base = inv.subtotal if inv.subtotal is not None else items_sum
    expected_total = round(base + (inv.tax or 0), 2)
    if abs(expected_total - inv.total) > TOLERANCE:
        issues.append(f"Total {_money(inv.total)} doesn't match subtotal + tax ({_money(expected_total)})")

    invoice_date, due_date = _parse_date(inv.invoice_date), _parse_date(inv.due_date)
    if inv.invoice_date and not invoice_date:
        issues.append(f"Invoice date '{inv.invoice_date}' is not a valid date")
    if invoice_date and due_date and due_date < invoice_date:
        issues.append("Due date is before the invoice date")

    if (inv.vendor_name.strip().lower(), inv.invoice_number.strip().lower()) in existing:
        issues.append(f"Duplicate: invoice {inv.invoice_number} from {inv.vendor_name} was already received")

    for name in inv.uncertain_fields:
        issues.append(f"AI was unsure about: {name.replace('_', ' ')}")

    return Result("needs_review" if issues else "approved", issues)


def key(inv: Invoice) -> tuple[str, str]:
    return inv.vendor_name.strip().lower(), inv.invoice_number.strip().lower()
