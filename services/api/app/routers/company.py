import hashlib
import secrets
from uuid import UUID
from zoneinfo import available_timezones

import structlog
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser, current_user, get_redis, require_active_org_user, require_org_admin
from app.errors import forbidden, not_found, validation_error
from app.models.api_key import ApiKey
from app.models.company import CompanyLicense, CompanySettings
from app.schemas.common import ERROR_RESPONSES
from app.schemas.company import (
    ApiKeyCreatedOut,
    ApiKeyListResponse,
    ApiKeyOut,
    CompanyLicenseOut,
    CompanySettingsOut,
    CreateApiKeyRequest,
    UpdateCompanySettingsRequest,
)
from app.services.cache import SETTINGS_CACHE_TTL, cache_key, cached, invalidate_company
from app.services.tokens import utcnow

router = APIRouter(prefix="/company", tags=["company"])
log = structlog.get_logger()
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
    rds=Depends(get_redis),
) -> CompanySettingsOut:
    assert user.company_id is not None
    key = cache_key(rds, user.company_id, "settings")

    async def _load() -> dict:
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
        ).model_dump(mode="json")

    data = await cached(rds, key, SETTINGS_CACHE_TTL, _load)
    return CompanySettingsOut.model_validate(data)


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
    rds=Depends(get_redis),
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
    invalidate_company(rds, user.company_id)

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


@router.post(
    "/api-keys",
    response_model=ApiKeyCreatedOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new ingest API key (Organization Admin only; raw key shown once)",
    responses=ERROR_RESPONSES,
)
async def create_api_key(
    body: CreateApiKeyRequest,
    user: CurrentUser = Depends(require_org_admin),
    session: AsyncSession = Depends(get_session),
    rds=Depends(get_redis),
) -> ApiKeyCreatedOut:
    assert user.company_id is not None
    raw_key = f"tiq_{secrets.token_urlsafe(32)}"
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    row = ApiKey(company_id=user.company_id, key_hash=key_hash, name=body.name)
    session.add(row)
    await session.commit()
    await session.refresh(row)

    try:
        rds.set(f"apikey:{key_hash}", user.company_id)
    except Exception:
        log.warning("api_key.redis_sync_failed", company_id=user.company_id, key_id=str(row.key_id))

    log.info("api_key.created", company_id=user.company_id, key_id=str(row.key_id), actor_id=str(user.user_id))
    return ApiKeyCreatedOut(
        key_id=row.key_id,
        company_id=row.company_id,
        name=row.name,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
        api_key=raw_key,
    )


@router.get(
    "/api-keys",
    response_model=ApiKeyListResponse,
    summary="List company API keys (Organization Admin only)",
    responses=ERROR_RESPONSES,
)
async def list_api_keys(
    user: CurrentUser = Depends(require_org_admin),
    session: AsyncSession = Depends(get_session),
) -> ApiKeyListResponse:
    assert user.company_id is not None
    rows = (
        await session.execute(
            select(ApiKey).where(ApiKey.company_id == user.company_id).order_by(ApiKey.created_at.desc())
        )
    ).scalars().all()
    return ApiKeyListResponse(
        items=[
            ApiKeyOut(
                key_id=r.key_id,
                company_id=r.company_id,
                name=r.name,
                created_at=r.created_at,
                revoked_at=r.revoked_at,
            )
            for r in rows
        ]
    )


@router.post(
    "/api-keys/{key_id}/revoke",
    response_model=ApiKeyOut,
    summary="Revoke an ingest API key (Organization Admin only)",
    responses=ERROR_RESPONSES,
)
async def revoke_api_key(
    key_id: UUID,
    user: CurrentUser = Depends(require_org_admin),
    session: AsyncSession = Depends(get_session),
    rds=Depends(get_redis),
) -> ApiKeyOut:
    assert user.company_id is not None
    row = (
        await session.execute(
            select(ApiKey).where(ApiKey.key_id == key_id, ApiKey.company_id == user.company_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found("API key not found.")

    if row.revoked_at is None:
        row.revoked_at = utcnow()
        await session.commit()
        try:
            rds.delete(f"apikey:{row.key_hash}")
        except Exception:
            log.warning("api_key.redis_delete_failed", company_id=user.company_id, key_id=str(row.key_id))
        log.info("api_key.revoked", company_id=user.company_id, key_id=str(row.key_id), actor_id=str(user.user_id))

    return ApiKeyOut(
        key_id=row.key_id,
        company_id=row.company_id,
        name=row.name,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
    )
