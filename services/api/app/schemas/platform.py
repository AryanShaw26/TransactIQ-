from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import LicenseStatus, StrictRequest


class PlatformCompanyOut(BaseModel):
    company_id: str
    name: str
    created_at: datetime
    user_count: int
    license_status: LicenseStatus | None = None
    plan_name: str | None = None


class PlatformCompaniesResponse(BaseModel):
    items: list[PlatformCompanyOut]


class PlatformLicenseOut(BaseModel):
    license_id: UUID
    company_id: str
    company_name: str
    plan_name: str
    status: LicenseStatus
    issued_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    revoked_by_user_id: UUID | None = None
    revocation_note: str | None = None


class PlatformLicensesResponse(BaseModel):
    items: list[PlatformLicenseOut]


class RevokeLicenseRequest(StrictRequest):
    note: str | None = Field(default=None, max_length=500)
