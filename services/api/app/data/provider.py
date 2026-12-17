from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from app.schemas.alert import AlertListResponse, AlertOut
from app.schemas.analytics import (
    AnalyticsByCategoryOut,
    AnalyticsSummaryOut,
    AnalyticsTimeseriesOut,
    AnalyticsTopRiskOut,
)
from app.schemas.common import AlertStatus, Decision, Severity, Window
from app.schemas.system import SystemStatsOut
from app.schemas.transaction import TransactionListResponse, TransactionOut


@dataclass
class TxnFilters:
    decision: list[Decision] | None = None
    category: str | None = None
    employee_id: str | None = None
    vendor_id: str | None = None
    search: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


@dataclass
class UserRef:
    user_id: UUID
    name: str


class DataProvider(Protocol):
    source: Literal["demo", "live"]

    async def list_transactions(
        self,
        company_id: str,
        filters: TxnFilters,
        limit: int,
        cursor: str | None,
    ) -> TransactionListResponse: ...

    async def get_transaction(self, company_id: str, txn_id: UUID) -> TransactionOut | None: ...

    async def list_alerts(
        self,
        company_id: str,
        status: AlertStatus | None,
        severity: Severity | None,
        limit: int,
        cursor: str | None,
    ) -> AlertListResponse: ...

    async def get_alert(self, company_id: str, alert_id: int) -> AlertOut | None: ...

    async def update_alert(
        self,
        company_id: str,
        alert_id: int,
        status: AlertStatus,
        note: str | None,
        reviewer: UserRef,
    ) -> AlertOut | None: ...

    async def summary(self, company_id: str, window: Window) -> AnalyticsSummaryOut: ...

    async def timeseries(self, company_id: str, window: Window) -> AnalyticsTimeseriesOut: ...

    async def by_category(self, company_id: str, window: Window) -> AnalyticsByCategoryOut: ...

    async def top_risk(
        self,
        company_id: str,
        entity: Literal["employee", "vendor"],
        window: Window,
    ) -> AnalyticsTopRiskOut: ...

    async def system_stats(self, company_id: str) -> SystemStatsOut: ...
