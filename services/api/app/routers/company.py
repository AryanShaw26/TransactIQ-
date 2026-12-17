from zoneinfo import available_timezones

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser, current_user, require_active_org_user, require_org_admin
from app.errors import forbidden, not_found, validation_error
from app.models.company import CompanyLicense, CompanySettings
from app.schemas.common import ERROR_RESPONSES
from app.schemas.company import CompanyLicenseOut, CompanySettingsOut, UpdateCompanySettingsRequest
from app.services.tokens import utcnow

router = APIRouter(prefix="/company", tags=["company"])
_VALID_TIMEZONES = available_timezones()


@router.get(
    "/settings",
    response_model=CompanySettingsOut,
    summary="Get current company settings",
    responses=ERROR_RESPONSES,
)
async def get_company_settings(
    user: CurrentUser = Depends(require_active_org_user),
    session: AsyncSession = Depends(get_session),
) -> CompanySettingsOut:
    assert user.company_id is not None
    row = await session.get(CompanySettings, user.company_id)
    if row is None:
        raise not_found("Company settings not found.")
    return CompanySettingsOut(
        company_id=row.company_id,
        approval_limit=row.approval_limit,
        review_threshold=row.review_threshold,
        block_threshold=row.block_threshold,
        timezone=row.timezone,
        updated_at=row.updated_at,
    )


@router.patch(
    "/settings",
    response_model=CompanySettingsOut,
    summary="Update company settings (Organization Admin only)",
    responses=ERROR_RESPONSES,
)
async def update_company_settings(
    body: UpdateCompanySettingsRequest,
    user: CurrentUser = Depends(require_org_admin),
    session: AsyncSession = Depends(get_session),
) -> CompanySettingsOut:
    assert user.company_id is not None
    row = await session.get(CompanySettings, user.company_id)
    if row is None:
        raise not_found("Company settings not found.")

    new_limit = body.approval_limit if body.approval_limit is not None else row.approval_limit
    new_review = body.review_threshold if body.review_threshold is not None else row.review_threshold
    new_block = body.block_threshold if body.block_threshold is not None else row.block_threshold
    new_tz = body.timezone if body.timezone is not None else row.timezone

    if not (0 < new_review < new_block <= 1):
        raise validation_error(
            "Invalid risk thresholds.",
            [
                {
                    "field": "review_threshold",
                    "message": "Must satisfy 0 < review_threshold < block_threshold <= 1.",
                }
            ],
        )
    if new_tz not in _VALID_TIMEZONES:
        raise validation_error(
            "Invalid timezone.",
            [{"field": "timezone", "message": "Must be a valid IANA timezone name."}],
        )

    row.approval_limit = new_limit
    row.review_threshold = new_review
    row.block_threshold = new_block
    row.timezone = new_tz
    row.updated_at = utcnow()
    await session.commit()

    return CompanySettingsOut(
        company_id=row.company_id,
        approval_limit=row.approval_limit,
        review_threshold=row.review_threshold,
        block_threshold=row.block_threshold,
        timezone=row.timezone,
        updated_at=row.updated_at,
    )


@router.get(
    "/license",
    response_model=CompanyLicenseOut,
    summary="View own company licence status",
    responses=ERROR_RESPONSES,
)
async def get_company_license(
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> CompanyLicenseOut:
    if user.company_id is None or user.role not in ("org_admin", "finance_user"):
        raise forbidden("Only Organization Admin or Finance User can view company licence details.")
    lic = (
        await session.execute(
            select(CompanyLicense)
            .where(CompanyLicense.company_id == user.company_id)
            .order_by(CompanyLicense.issued_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if lic is None:
        raise not_found("Company licence not found.")
    return CompanyLicenseOut(
        license_id=lic.license_id,
        company_id=lic.company_id,
        plan_name=lic.plan_name,
        status=lic.status,  # type: ignore[arg-type]
        issued_at=lic.issued_at,
        expires_at=lic.expires_at,
        revoked_at=lic.revoked_at,
        revocation_note=lic.revocation_note,
    )
