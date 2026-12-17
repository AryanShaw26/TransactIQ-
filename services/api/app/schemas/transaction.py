from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import Channel, Decision, Money


class RuleReason(BaseModel):
    type: Literal["rule"] = "rule"
    code: str
    detail: str
    weight: float


class ModelReason(BaseModel):
    type: Literal["model"] = "model"
    feature: str
    contribution: float


class ReceiptReason(BaseModel):
    type: Literal["receipt"] = "receipt"
    code: str
    detail: str


Reason = RuleReason | ModelReason | ReceiptReason


class TransactionOut(BaseModel):
    txn_id: UUID
    company_id: str
    employee_id: str
    vendor_id: str
    category: str
    amount: Money
    currency: str
    country: str
    channel: Channel
    invoice_no: str | None = None
    occurred_at: datetime
    approver_id: str | None = None
    vendor_gstin: str | None = None
    vendor_account_hash: str | None = None
    receipt_id: UUID | None = None
    ingested_at: datetime | None = None
    risk_score: float | None = None
    rule_score: float | None = None
    ml_score: float | None = None
    decision: Decision | None = None
    reasons: list[Reason] = []
    model_version: str | None = None
    scored_at: datetime | None = None
    latency_ms: int | None = None
    score_revision: int = 1
    shadow_score: float | None = None


class TransactionListResponse(BaseModel):
    items: list[TransactionOut]
    next_cursor: str | None = None
