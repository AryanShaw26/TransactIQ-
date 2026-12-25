from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic import model_validator

Channel = Literal["card", "invoice", "reimbursement", "payroll"]
Domain = Literal["card", "expense", "payment", "vendor_invoice"]


class VendorInvoiceLineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    unit_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    line_total: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class TransactionEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    txn_id: UUID
    company_id: str | None = Field(default=None, min_length=3, max_length=40)
    employee_id: str = Field(min_length=1, max_length=64)
    vendor_id: str = Field(min_length=1, max_length=64)
    category: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    country: str = Field(default="IN", min_length=2, max_length=2)
    channel: Channel = "card"
    domain: Domain | None = None
    invoice_no: str | None = Field(default=None, max_length=128)
    invoice_id: str | None = Field(default=None, max_length=128)
    invoice_number: str | None = Field(default=None, max_length=128)
    vendor_onboarding_date: datetime | None = None
    invoice_item_count: int | None = Field(default=None, ge=0, le=10000)
    invoice_total_quantity: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    invoice_line_items: list[VendorInvoiceLineItemIn] | None = None
    invoice_total: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    occurred_at: datetime
    approver_id: str | None = Field(default=None, max_length=64)
    vendor_gstin: str | None = Field(default=None, max_length=15)
    vendor_account_hash: str | None = Field(default=None, max_length=128)
    receipt_id: UUID | None = None

    @field_validator("currency", "country")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def validate_vendor_invoice_fields(self) -> "TransactionEventIn":
        is_invoice_domain = self.domain == "vendor_invoice" or (
            self.channel == "invoice" and any(
                value is not None
                for value in (
                    self.invoice_id,
                    self.invoice_number,
                    self.vendor_onboarding_date,
                    self.invoice_line_items,
                    self.invoice_total,
                )
            )
        )
        if not is_invoice_domain:
            return self

        required = (
            "invoice_id",
            "invoice_number",
            "vendor_onboarding_date",
            "invoice_line_items",
            "invoice_total",
        )
        values = {
            "invoice_id": self.invoice_id,
            "invoice_number": self.invoice_number,
            "vendor_onboarding_date": self.vendor_onboarding_date,
            "invoice_line_items": self.invoice_line_items,
            "invoice_total": self.invoice_total,
        }
        missing = [name for name, value in values.items() if value is None or value == []]
        if missing:
            raise ValueError("missing Vendor Invoice fields: " + ", ".join(missing))

        assert self.invoice_line_items is not None
        assert self.invoice_total is not None
        if not self.invoice_line_items:
            raise ValueError("Vendor Invoice must contain at least one line item")

        total_quantity = sum(
            (item.quantity for item in self.invoice_line_items),
            Decimal("0"),
        )
        line_total = sum(
            (item.line_total for item in self.invoice_line_items),
            Decimal("0"),
        )
        tolerance = Decimal("0.01")
        if abs(line_total - self.invoice_total) > tolerance:
            raise ValueError("invoice_total must equal the sum of invoice line totals")
        if abs(
            sum(
                (item.quantity * item.unit_price for item in self.invoice_line_items),
                Decimal("0"),
            )
            - line_total
        ) > tolerance:
            raise ValueError("line totals must equal quantity multiplied by unit price")

        if self.invoice_item_count is not None and self.invoice_item_count != len(self.invoice_line_items):
            raise ValueError("invoice_item_count must equal the invoice line-item count")
        if (
            self.invoice_total_quantity is not None
            and abs(self.invoice_total_quantity - total_quantity) > Decimal("0.0001")
        ):
            raise ValueError("invoice_total_quantity must equal the sum of line quantities")
        return self


class TransactionBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TransactionEventIn] = Field(min_length=1, max_length=500)


class IngestAcceptedOut(BaseModel):
    status: str = "accepted"
    accepted: int
    txn_ids: list[UUID]
