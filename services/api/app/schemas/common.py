from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, PlainSerializer

Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: format(v, ".2f"), return_type=str, when_used="json"),
]

Decision = Literal["APPROVE", "REVIEW", "BLOCK"]
AlertStatus = Literal["OPEN", "CONFIRMED_FRAUD", "FALSE_POSITIVE"]
Severity = Literal["MEDIUM", "HIGH"]
Role = Literal["platform_owner", "org_admin", "department_manager", "employee", "finance_user"]
Channel = Literal["card", "invoice", "reimbursement", "payroll"]
Window = Literal["1h", "24h", "7d"]
LicenseStatus = Literal["active", "revoked", "expired"]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorDetail(BaseModel):
    field: str | None = None
    reason: str | None = None
    message: str | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, Any]] = []
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "Unauthorized"},
    403: {"model": ErrorResponse, "description": "Forbidden"},
    404: {"model": ErrorResponse, "description": "Not Found"},
    422: {"model": ErrorResponse, "description": "Validation Error"},
}
