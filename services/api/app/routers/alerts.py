from fastapi import APIRouter, Depends, Query, Response

from app.data.provider import DataProvider, UserRef
from app.deps import CurrentUser, get_provider, get_redis, require_finance_or_admin, set_data_source_header
from app.errors import not_found
from app.schemas.alert import AlertListResponse, AlertOut, UpdateAlertRequest
from app.schemas.common import ERROR_RESPONSES, AlertStatus, Severity
from app.services.cache import invalidate_company

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get(
    "",
    response_model=AlertListResponse,
    summary="List alerts with status/severity filters and keyset pagination",
    responses=ERROR_RESPONSES,
)
async def list_alerts(
    response: Response,
    status: AlertStatus | None = Query(default=None),
    severity: Severity | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=512),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> AlertListResponse:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    return await provider.list_alerts(user.company_id, status, severity, limit, cursor)


@router.get(
    "/{alert_id}",
    response_model=AlertOut,
    summary="Get a single alert",
    responses=ERROR_RESPONSES,
)
async def get_alert(
    alert_id: int,
    response: Response,
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> AlertOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    alert = await provider.get_alert(user.company_id, alert_id)
    if alert is None:
        raise not_found("Alert not found.")
    return alert


@router.patch(
    "/{alert_id}",
    response_model=AlertOut,
    summary="Update alert status and review note",
    responses=ERROR_RESPONSES,
)
async def update_alert(
    alert_id: int,
    body: UpdateAlertRequest,
    response: Response,
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
    rds=Depends(get_redis),
) -> AlertOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    updated = await provider.update_alert(
        user.company_id,
        alert_id,
        body.status,
        body.note,
        UserRef(user_id=user.user_id, name=user.name),
    )
    if updated is None:
        raise not_found("Alert not found.")
    invalidate_company(rds, user.company_id)
    return updated
