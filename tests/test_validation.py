"""Validation tests with hand-made invoices, so they never call the AI."""
from schema import Invoice, LineItem
from validation import key, validate


def make(**changes):
    data = dict(
        vendor_name="Summit Print & Signs", vendor_email=None, invoice_number="SP-4502",
        invoice_date="2026-12-11", due_date="2027-01-10", currency="USD",
        line_items=[LineItem(description="Banner", quantity=2, unit_price=145, amount=290),
                    LineItem(description="Cards", quantity=4, unit_price=65, amount=260)],
        subtotal=550, tax=45.38, total=595.38, uncertain_fields=[],
    )
    data.update(changes)
    return Invoice(**data)


def test_correct_invoice_is_approved():
    result = validate(make())
    assert result.status == "approved" and result.issues == []


def test_wrong_total_needs_review():
    result = validate(make(total=1250.00))
    assert result.status == "needs_review"
    assert "Total $1,250.00 doesn't match subtotal + tax ($595.38)" in result.issues


def test_wrong_line_amount_is_caught():
    items = [LineItem(description="Banner", quantity=2, unit_price=145, amount=300),
             LineItem(description="Cards", quantity=4, unit_price=65, amount=260)]
    result = validate(make(line_items=items, subtotal=560, total=605.38))
    assert any("Banner" in i for i in result.issues)


def test_subtotal_mismatch_is_caught():
    result = validate(make(subtotal=600, total=645.38))
    assert any("Line items add up to $550.00" in i for i in result.issues)


def test_duplicate_is_caught():
    first = make()
    result = validate(make(), existing={key(first)})
    assert any(i.startswith("Duplicate") for i in result.issues)


def test_bad_dates_and_uncertain_fields_need_review():
    result = validate(make(due_date="2026-12-01", uncertain_fields=["tax"]))
    assert "Due date is before the invoice date" in result.issues
    assert "AI was unsure about: tax" in result.issues


def test_rounding_cents_are_allowed():
    assert validate(make(total=595.39)).status == "approved"
