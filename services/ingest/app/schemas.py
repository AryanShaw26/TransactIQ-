from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Channel = Literal["card", "invoice", "reimbursement", "payroll"]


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
    invoice_no: str | None = Field(default=None, max_length=128)
    occurred_at: datetime
    approver_id: str | None = Field(default=None, max_length=64)
    vendor_gstin: str | None = Field(default=None, max_length=15)
    vendor_account_hash: str | None = Field(default=None, max_length=128)
    receipt_id: UUID | None = None

    @field_validator("currency", "country")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()


class TransactionBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TransactionEventIn] = Field(min_length=1, max_length=500)


class IngestAcceptedOut(BaseModel):
    status: str = "accepted"
    accepted: int
    txn_ids: list[UUID]
