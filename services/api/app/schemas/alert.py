from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import AlertStatus, Decision, Money, Severity, StrictRequest
from app.schemas.transaction import Reason


class AlertReviewer(BaseModel):
    user_id: UUID
    name: str


class AlertTransactionSummary(BaseModel):
    employee_id: str
    vendor_id: str
    category: str
    amount: Money
    currency: str
    decision: Decision
    risk_score: float
    reasons: list[Reason] = []


class AlertOut(BaseModel):
    alert_id: int
    txn_id: UUID
    severity: Severity
    status: AlertStatus
    reviewer: AlertReviewer | None = None
    note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    transaction: AlertTransactionSummary


class AlertListResponse(BaseModel):
    items: list[AlertOut]
    next_cursor: str | None = None


class UpdateAlertRequest(StrictRequest):
    status: AlertStatus
    note: str | None = Field(default=None, max_length=2000)
