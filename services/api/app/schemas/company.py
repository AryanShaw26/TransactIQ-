from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import LicenseStatus, Money, StrictRequest


class CompanySettingsOut(BaseModel):
    company_id: str
    approval_limit: Money
    review_threshold: float
    block_threshold: float
    timezone: str
    updated_at: datetime


class UpdateCompanySettingsRequest(StrictRequest):
    approval_limit: Decimal | None = Field(default=None, gt=0, le=Decimal("1000000000"))
    review_threshold: float | None = Field(default=None, gt=0, lt=1)
    block_threshold: float | None = Field(default=None, gt=0, le=1)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)


class CompanyLicenseOut(BaseModel):
    license_id: UUID
    company_id: str
    plan_name: str
    status: LicenseStatus
    issued_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    revocation_note: str | None = None


class CreateApiKeyRequest(StrictRequest):
    name: str = Field(min_length=2, max_length=80)


class ApiKeyOut(BaseModel):
    key_id: UUID
    company_id: str
    name: str
    created_at: datetime
    revoked_at: datetime | None = None


class ApiKeyCreatedOut(ApiKeyOut):
    api_key: str


class ApiKeyListResponse(BaseModel):
    items: list[ApiKeyOut]
