"""The fields we pull out of every invoice. The AI must return exactly this shape."""
from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    amount: float = Field(description="Line total as printed on the invoice")


class Invoice(BaseModel):
    vendor_name: str
    vendor_email: str | None
    invoice_number: str
    invoice_date: str = Field(description="YYYY-MM-DD")
    due_date: str | None = Field(description="YYYY-MM-DD, or null if not shown")
    currency: str = Field(description="3-letter code, e.g. USD")
    line_items: list[LineItem]
    subtotal: float | None
    tax: float | None
    total: float = Field(description="Amount due as printed on the invoice")
    uncertain_fields: list[str] = Field(
        description="Names of fields that were hard to read or missing, so a person can check them")
