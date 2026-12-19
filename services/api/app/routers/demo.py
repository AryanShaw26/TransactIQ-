import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import CurrentUser, require_org_admin
from app.errors import AppError
from app.models.company import CompanySettings
from app.schemas.common import ERROR_RESPONSES
from app.schemas.demo import AttackType, DemoAttackOut, DemoStreamOut, DemoStreamRequest

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post(
    "/attack",
    response_model=DemoAttackOut,
    summary="Trigger a simulated fraud attack (Organization Admin only)",
    responses=ERROR_RESPONSES,
)
async def trigger_attack(
    type: AttackType = Query(...),
    user: CurrentUser = Depends(require_org_admin),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> DemoAttackOut:
    assert user.company_id is not None
    comp_settings = await session.get(CompanySettings, user.company_id)
    approval_limit = float(comp_settings.approval_limit) if comp_settings else 10000.0
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.simulator_url.rstrip('/')}/attack",
                params={"type": type, "approval_limit": approval_limit},
            )
    except Exception as exc:
        raise AppError(503, "unavailable", "Simulator service unavailable.") from exc

    if resp.status_code >= 400:
        raise AppError(503, "unavailable", f"Simulator error ({resp.status_code}).")
    return DemoAttackOut.model_validate(resp.json())


@router.post(
    "/stream",
    response_model=DemoStreamOut,
    summary="Start, stop, or inspect the simulated transaction stream (Organization Admin only)",
    responses=ERROR_RESPONSES,
)
async def control_stream(
    body: DemoStreamRequest,
    _: CurrentUser = Depends(require_org_admin),
    settings: Settings = Depends(get_settings),
) -> DemoStreamOut:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.simulator_url.rstrip('/')}/stream",
                json=body.model_dump(exclude_none=True),
            )
    except Exception as exc:
        raise AppError(503, "unavailable", "Simulator service unavailable.") from exc

    if resp.status_code >= 400:
        raise AppError(503, "unavailable", f"Simulator error ({resp.status_code}).")
    return DemoStreamOut.model_validate(resp.json())
