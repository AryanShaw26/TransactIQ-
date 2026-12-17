import structlog
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser, require_platform_owner
from app.errors import not_found
from app.models.company import Company, CompanyLicense
from app.models.user import User
from app.schemas.common import ERROR_RESPONSES
from app.schemas.platform import (
    PlatformCompaniesResponse,
    PlatformCompanyOut,
    PlatformLicenseOut,
    PlatformLicensesResponse,
    RevokeLicenseRequest,
)
from app.services.tokens import utcnow

router = APIRouter(prefix="/platform", tags=["platform"])
log = structlog.get_logger()


@router.get(
    "/companies",
    response_model=PlatformCompaniesResponse,
    summary="List all registered companies (Platform Owner only)",
    responses=ERROR_RESPONSES,
)
async def list_companies(
    _: CurrentUser = Depends(require_platform_owner),
    session: AsyncSession = Depends(get_session),
) -> PlatformCompaniesResponse:
    companies = (await session.execute(select(Company).order_by(Company.created_at.desc()))).scalars().all()
    user_counts = dict(
        (
            await session.execute(
                select(User.company_id, func.count())
                .where(User.company_id.is_not(None))
                .group_by(User.company_id)
            )
        ).all()
    )
    licenses = (
        (await session.execute(select(CompanyLicense).order_by(CompanyLicense.issued_at.desc())))
        .scalars()
        .all()
    )
    latest_license: dict[str, CompanyLicense] = {}
    for lic in licenses:
        if lic.company_id not in latest_license:
            latest_license[lic.company_id] = lic

    items = [
        PlatformCompanyOut(
            company_id=c.company_id,
            name=c.name,
            created_at=c.created_at,
            user_count=int(user_counts.get(c.company_id, 0)),
            license_status=latest_license[c.company_id].status if c.company_id in latest_license else None,  # type: ignore[arg-type]
            plan_name=latest_license[c.company_id].plan_name if c.company_id in latest_license else None,
        )
        for c in companies
    ]
    return PlatformCompaniesResponse(items=items)


@router.get(
    "/licenses",
    response_model=PlatformLicensesResponse,
    summary="List all company licences (Platform Owner only)",
    responses=ERROR_RESPONSES,
)
async def list_licenses(
    _: CurrentUser = Depends(require_platform_owner),
    session: AsyncSession = Depends(get_session),
) -> PlatformLicensesResponse:
    rows = (
        await session.execute(
            select(CompanyLicense, Company.name)
            .join(Company, Company.company_id == CompanyLicense.company_id)
            .order_by(CompanyLicense.issued_at.desc())
        )
    ).all()
    items = [
        PlatformLicenseOut(
            license_id=lic.license_id,
            company_id=lic.company_id,
            company_name=comp_name,
            plan_name=lic.plan_name,
            status=lic.status,  # type: ignore[arg-type]
            issued_at=lic.issued_at,
            expires_at=lic.expires_at,
            revoked_at=lic.revoked_at,
            revoked_by_user_id=lic.revoked_by_user_id,
            revocation_note=lic.revocation_note,
        )
        for lic, comp_name in rows
    ]
    return PlatformLicensesResponse(items=items)


@router.post(
    "/companies/{company_id}/license/revoke",
    response_model=PlatformLicenseOut,
    summary="Revoke a company's licence (Platform Owner only)",
    responses=ERROR_RESPONSES,
)
async def revoke_license(
    company_id: str,
    body: RevokeLicenseRequest | None = None,
    owner: CurrentUser = Depends(require_platform_owner),
    session: AsyncSession = Depends(get_session),
) -> PlatformLicenseOut:
    company = await session.get(Company, company_id)
    if company is None:
        raise not_found("Company not found.")
    lic = (
        await session.execute(
            select(CompanyLicense)
            .where(CompanyLicense.company_id == company_id)
            .order_by(CompanyLicense.issued_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if lic is None:
        raise not_found("Company licence not found.")

    lic.status = "revoked"
    lic.revoked_at = utcnow()
    lic.revoked_by_user_id = owner.user_id
    lic.revocation_note = body.note if body else None
    await session.commit()

    log.info(
        "platform.license.revoked",
        company_id=company_id,
        license_id=str(lic.license_id),
        actor_id=str(owner.user_id),
    )
    return PlatformLicenseOut(
        license_id=lic.license_id,
        company_id=lic.company_id,
        company_name=company.name,
        plan_name=lic.plan_name,
        status=lic.status,  # type: ignore[arg-type]
        issued_at=lic.issued_at,
        expires_at=lic.expires_at,
        revoked_at=lic.revoked_at,
        revoked_by_user_id=lic.revoked_by_user_id,
        revocation_note=lic.revocation_note,
    )


@router.post(
    "/companies/{company_id}/license/reactivate",
    response_model=PlatformLicenseOut,
    summary="Reactivate a company's licence (Platform Owner only)",
    responses=ERROR_RESPONSES,
)
async def reactivate_license(
    company_id: str,
    owner: CurrentUser = Depends(require_platform_owner),
    session: AsyncSession = Depends(get_session),
) -> PlatformLicenseOut:
    company = await session.get(Company, company_id)
    if company is None:
        raise not_found("Company not found.")
    lic = (
        await session.execute(
            select(CompanyLicense)
            .where(CompanyLicense.company_id == company_id)
            .order_by(CompanyLicense.issued_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if lic is None:
        raise not_found("Company licence not found.")

    lic.status = "active"
    lic.revoked_at = None
    lic.revoked_by_user_id = None
    lic.revocation_note = None
    await session.commit()

    log.info(
        "platform.license.reactivated",
        company_id=company_id,
        license_id=str(lic.license_id),
        actor_id=str(owner.user_id),
    )
    return PlatformLicenseOut(
        license_id=lic.license_id,
        company_id=lic.company_id,
        company_name=company.name,
        plan_name=lic.plan_name,
        status=lic.status,  # type: ignore[arg-type]
        issued_at=lic.issued_at,
        expires_at=lic.expires_at,
        revoked_at=lic.revoked_at,
        revoked_by_user_id=lic.revoked_by_user_id,
        revocation_note=lic.revocation_note,
    )
