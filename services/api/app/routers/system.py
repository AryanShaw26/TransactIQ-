from fastapi import APIRouter, Depends, Response

from app.data.provider import DataProvider
from app.deps import CurrentUser, get_provider, require_finance_or_admin, set_data_source_header
from app.schemas.common import ERROR_RESPONSES
from app.schemas.system import SystemStatsOut

router = APIRouter(prefix="/system", tags=["system"])


@router.get(
    "/stats",
    response_model=SystemStatsOut,
    summary="Get system health statistics (illustrative demo data in V1)",
    responses=ERROR_RESPONSES,
)
async def system_stats(
    response: Response,
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> SystemStatsOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    return await provider.system_stats(user.company_id)
