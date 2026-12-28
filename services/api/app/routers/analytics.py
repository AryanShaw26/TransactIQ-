from typing import Literal

from fastapi import APIRouter, Depends, Query, Response

from app.data.provider import DataProvider
from app.deps import CurrentUser, get_provider, get_redis, require_finance_or_admin, set_data_source_header
from app.schemas.analytics import (
    AnalyticsByCategoryOut,
    AnalyticsSummaryOut,
    AnalyticsTimeseriesOut,
    AnalyticsTopRiskOut,
)
from app.schemas.common import ERROR_RESPONSES, Window
from app.services.cache import ANALYTICS_CACHE_TTL, cache_key, cached

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/summary",
    response_model=AnalyticsSummaryOut,
    summary="Get analytics summary KPIs and decision mix",
    responses=ERROR_RESPONSES,
)
async def summary(
    response: Response,
    window: Window = Query(default="24h"),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
    rds=Depends(get_redis),
) -> AnalyticsSummaryOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    key = cache_key(rds, user.company_id, "summary", window)

    async def _load() -> dict:
        res = await provider.summary(user.company_id, window)
        return res.model_dump(mode="json")

    data = await cached(rds, key, ANALYTICS_CACHE_TTL, _load)
    return AnalyticsSummaryOut.model_validate(data)


@router.get(
    "/timeseries",
    response_model=AnalyticsTimeseriesOut,
    summary="Get transaction and flagged event timeseries",
    responses=ERROR_RESPONSES,
)
async def timeseries(
    response: Response,
    window: Window = Query(default="24h"),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> AnalyticsTimeseriesOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    return await provider.timeseries(user.company_id, window)


@router.get(
    "/by-category",
    response_model=AnalyticsByCategoryOut,
    summary="Get flagged spend breakdown by category",
    responses=ERROR_RESPONSES,
)
async def by_category(
    response: Response,
    window: Window = Query(default="7d"),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> AnalyticsByCategoryOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    return await provider.by_category(user.company_id, window)


@router.get(
    "/top-risk",
    response_model=AnalyticsTopRiskOut,
    summary="Get top-risk employees or vendors",
    responses=ERROR_RESPONSES,
)
async def top_risk(
    response: Response,
    entity: Literal["employee", "vendor"] = Query(default="employee"),
    window: Window = Query(default="7d"),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> AnalyticsTopRiskOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    return await provider.top_risk(user.company_id, entity, window)
