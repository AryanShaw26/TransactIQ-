from typing import Literal
from uuid import UUID

from app.data.provider import TxnFilters, UserRef
from app.errors import AppError
from app.schemas.alert import AlertListResponse, AlertOut
from app.schemas.analytics import (
    AnalyticsByCategoryOut,
    AnalyticsSummaryOut,
    AnalyticsTimeseriesOut,
    AnalyticsTopRiskOut,
)
from app.schemas.common import AlertStatus, Severity, Window
from app.schemas.system import SystemStatsOut
from app.schemas.transaction import TransactionListResponse, TransactionOut


def _unavailable() -> AppError:
    return AppError(503, "unavailable", "Live data is not available in Version 1")


class LiveProvider:
    source: Literal["demo", "live"] = "live"

    async def list_transactions(
        self, company_id: str, filters: TxnFilters, limit: int, cursor: str | None
    ) -> TransactionListResponse:
        raise _unavailable()

    async def get_transaction(self, company_id: str, txn_id: UUID) -> TransactionOut | None:
        raise _unavailable()

    async def list_alerts(
        self,
        company_id: str,
        status: AlertStatus | None,
        severity: Severity | None,
        limit: int,
        cursor: str | None,
    ) -> AlertListResponse:
        raise _unavailable()

    async def get_alert(self, company_id: str, alert_id: int) -> AlertOut | None:
        raise _unavailable()

    async def update_alert(
        self, company_id: str, alert_id: int, status: AlertStatus, note: str | None, reviewer: UserRef
    ) -> AlertOut | None:
        raise _unavailable()

    async def summary(self, company_id: str, window: Window) -> AnalyticsSummaryOut:
        raise _unavailable()

    async def timeseries(self, company_id: str, window: Window) -> AnalyticsTimeseriesOut:
        raise _unavailable()

    async def by_category(self, company_id: str, window: Window) -> AnalyticsByCategoryOut:
        raise _unavailable()

    async def top_risk(
        self, company_id: str, entity: Literal["employee", "vendor"], window: Window
    ) -> AnalyticsTopRiskOut:
        raise _unavailable()

    async def system_stats(self, company_id: str) -> SystemStatsOut:
        raise _unavailable()
