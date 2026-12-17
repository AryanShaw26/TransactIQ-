import base64
import hashlib
import json
import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.config import Settings
from app.data.mock_generator import CATEGORIES, CompanyDataset, build_dataset
from app.data.provider import TxnFilters, UserRef
from app.errors import validation_error
from app.schemas.alert import AlertListResponse, AlertOut, AlertReviewer
from app.schemas.analytics import (
    AnalyticsByCategoryOut,
    AnalyticsSummaryOut,
    AnalyticsTimeseriesOut,
    AnalyticsTopRiskOut,
    CategoryBreakdownItem,
    DecisionMix,
    TimeseriesPoint,
    TopRiskItem,
)
from app.schemas.common import AlertStatus, Severity, Window
from app.schemas.system import SystemStatsOut
from app.schemas.transaction import TransactionListResponse, TransactionOut


def _encode_cursor(dt: datetime, txn_id: UUID) -> str:
    payload = json.dumps({"s": dt.isoformat(), "t": str(txn_id)}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        obj = json.loads(raw.decode("utf-8"))
        dt = datetime.fromisoformat(obj["s"])
        tid = str(UUID(obj["t"]))
        return dt, tid
    except Exception as exc:
        raise validation_error(
            "Invalid pagination cursor.", [{"field": "cursor", "message": "Invalid cursor."}]
        ) from exc


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)
    return s[idx]


def _window_delta(window: Window) -> timedelta:
    if window == "1h":
        return timedelta(hours=1)
    if window == "7d":
        return timedelta(days=7)
    return timedelta(hours=24)


class MockProvider:
    source: Literal["demo", "live"] = "demo"

    def __init__(self, settings: Settings) -> None:
        self._seed = settings.mock_seed
        self._anchor_override = settings.mock_anchor
        self._cache: dict[tuple[str, int, datetime], CompanyDataset] = {}
        self._overlays: dict[str, dict[int, AlertOut]] = defaultdict(dict)

    def _get_anchor(self) -> datetime:
        if self._anchor_override is not None:
            a = self._anchor_override
            return a.replace(tzinfo=UTC) if a.tzinfo is None else a.astimezone(UTC)
        now = datetime.now(UTC)
        return datetime(now.year, now.month, now.day, tzinfo=UTC)

    def _dataset(self, company_id: str) -> CompanyDataset:
        anchor = self._get_anchor()
        key = (company_id, self._seed, anchor)
        ds = self._cache.get(key)
        if ds is None:
            ds = build_dataset(company_id, self._seed, anchor)
            self._cache[key] = ds
        return ds

    def _apply_overlay(self, company_id: str, alert: AlertOut) -> AlertOut:
        return self._overlays[company_id].get(alert.alert_id, alert)

    async def list_transactions(
        self,
        company_id: str,
        filters: TxnFilters,
        limit: int,
        cursor: str | None,
    ) -> TransactionListResponse:
        ds = self._dataset(company_id)
        cursor_key = _decode_cursor(cursor) if cursor else None

        items: list[TransactionOut] = []
        for t in ds.transactions:
            t_key = (t.scored_at or t.occurred_at, str(t.txn_id))
            if cursor_key is not None and t_key >= cursor_key:
                continue
            if filters.decision and t.decision not in filters.decision:
                continue
            if filters.category and t.category != filters.category:
                continue
            if filters.employee_id and t.employee_id != filters.employee_id:
                continue
            if filters.vendor_id and t.vendor_id != filters.vendor_id:
                continue
            if filters.date_from and t.occurred_at < filters.date_from:
                continue
            if filters.date_to and t.occurred_at > filters.date_to:
                continue
            if filters.search:
                q = filters.search.lower()
                if (
                    q not in t.employee_id.lower()
                    and q not in t.vendor_id.lower()
                    and q not in str(t.txn_id).lower()
                ):
                    continue
            items.append(t)
            if len(items) == limit + 1:
                break

        next_cursor = None
        if len(items) > limit:
            items = items[:limit]
            last = items[-1]
            next_cursor = _encode_cursor(last.scored_at or last.occurred_at, last.txn_id)

        return TransactionListResponse(items=items, next_cursor=next_cursor)

    async def get_transaction(self, company_id: str, txn_id: UUID) -> TransactionOut | None:
        return self._dataset(company_id).txn_by_id.get(txn_id)

    async def list_alerts(
        self,
        company_id: str,
        status: AlertStatus | None,
        severity: Severity | None,
        limit: int,
        cursor: str | None,
    ) -> AlertListResponse:
        ds = self._dataset(company_id)
        cursor_key = _decode_cursor(cursor) if cursor else None

        items: list[AlertOut] = []
        for raw_alert in ds.alerts:
            a = self._apply_overlay(company_id, raw_alert)
            a_key = (a.created_at, str(a.txn_id))
            if cursor_key is not None and a_key >= cursor_key:
                continue
            if status and a.status != status:
                continue
            if severity and a.severity != severity:
                continue
            items.append(a)
            if len(items) == limit + 1:
                break

        next_cursor = None
        if len(items) > limit:
            items = items[:limit]
            last = items[-1]
            next_cursor = _encode_cursor(last.created_at, last.txn_id)

        return AlertListResponse(items=items, next_cursor=next_cursor)

    async def get_alert(self, company_id: str, alert_id: int) -> AlertOut | None:
        raw = self._dataset(company_id).alert_by_id.get(alert_id)
        if raw is None:
            return None
        return self._apply_overlay(company_id, raw)

    async def update_alert(
        self,
        company_id: str,
        alert_id: int,
        status: AlertStatus,
        note: str | None,
        reviewer: UserRef,
    ) -> AlertOut | None:
        current = await self.get_alert(company_id, alert_id)
        if current is None:
            return None
        now = datetime.now(UTC)
        updated = current.model_copy(
            update={
                "status": status,
                "note": note,
                "reviewer": None
                if status == "OPEN"
                else AlertReviewer(user_id=reviewer.user_id, name=reviewer.name),
                "resolved_at": None if status == "OPEN" else now,
            }
        )
        self._overlays[company_id][alert_id] = updated
        return updated

    def _window_txns(
        self, company_id: str, window: Window
    ) -> tuple[CompanyDataset, list[TransactionOut], datetime]:
        ds = self._dataset(company_id)
        start = ds.anchor - _window_delta(window)
        txns = [t for t in ds.transactions if (t.scored_at or t.occurred_at) >= start]
        return ds, txns, start

    async def summary(self, company_id: str, window: Window) -> AnalyticsSummaryOut:
        ds, txns, _ = self._window_txns(company_id, window)
        events = len(txns)
        approve = sum(1 for t in txns if t.decision == "APPROVE")
        review = sum(1 for t in txns if t.decision == "REVIEW")
        block = sum(1 for t in txns if t.decision == "BLOCK")
        flagged = review + block
        flagged_pct = round((flagged / events) * 100, 2) if events else 0.0
        open_alerts = sum(1 for a in ds.alerts if self._apply_overlay(company_id, a).status == "OPEN")
        latencies = [t.latency_ms for t in txns if t.latency_ms is not None]
        return AnalyticsSummaryOut(
            window=window,
            events=events,
            flagged=flagged,
            flagged_pct=flagged_pct,
            open_alerts=open_alerts,
            p95_latency_ms=_p95(latencies),
            decision_mix=DecisionMix(APPROVE=approve, REVIEW=review, BLOCK=block),
        )

    async def timeseries(self, company_id: str, window: Window) -> AnalyticsTimeseriesOut:
        ds, txns, start = self._window_txns(company_id, window)
        if window == "1h":
            bucket_label: Literal["5m", "hour", "6h"] = "5m"
            step = timedelta(minutes=5)
            count = 12
        elif window == "7d":
            bucket_label = "6h"
            step = timedelta(hours=6)
            count = 28
        else:
            bucket_label = "hour"
            step = timedelta(hours=1)
            count = 24

        buckets: list[list[TransactionOut]] = [[] for _ in range(count)]
        for t in txns:
            ts = t.scored_at or t.occurred_at
            idx = int((ts - start).total_seconds() // step.total_seconds())
            if 0 <= idx < count:
                buckets[idx].append(t)

        points: list[TimeseriesPoint] = []
        for i in range(count):
            b_txns = buckets[i]
            flagged = sum(1 for t in b_txns if t.decision != "APPROVE")
            latencies = [t.latency_ms for t in b_txns if t.latency_ms is not None]
            points.append(
                TimeseriesPoint(
                    t=start + step * i,
                    events=len(b_txns),
                    flagged=flagged,
                    p95_latency_ms=_p95(latencies),
                )
            )
        return AnalyticsTimeseriesOut(window=window, bucket=bucket_label, points=points)

    async def by_category(self, company_id: str, window: Window) -> AnalyticsByCategoryOut:
        _, txns, _ = self._window_txns(company_id, window)
        counts: dict[str, int] = {c: 0 for c in CATEGORIES}
        flagged: dict[str, int] = {c: 0 for c in CATEGORIES}
        spend: dict[str, Decimal] = {c: Decimal("0.00") for c in CATEGORIES}

        for t in txns:
            counts[t.category] = counts.get(t.category, 0) + 1
            if t.decision != "APPROVE":
                flagged[t.category] = flagged.get(t.category, 0) + 1
                spend[t.category] = spend.get(t.category, Decimal("0.00")) + t.amount

        items = [
            CategoryBreakdownItem(
                category=cat,
                events=counts[cat],
                flagged=flagged[cat],
                flagged_spend=spend[cat],
            )
            for cat in CATEGORIES
        ]
        items.sort(key=lambda x: x.flagged_spend, reverse=True)
        return AnalyticsByCategoryOut(window=window, items=items)

    async def top_risk(
        self,
        company_id: str,
        entity: Literal["employee", "vendor"],
        window: Window,
    ) -> AnalyticsTopRiskOut:
        _, txns, _ = self._window_txns(company_id, window)
        counts: dict[str, int] = defaultdict(int)
        spend: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        max_risk: dict[str, float] = defaultdict(float)

        for t in txns:
            if t.decision == "APPROVE":
                continue
            key = t.employee_id if entity == "employee" else t.vendor_id
            counts[key] += 1
            spend[key] += t.amount
            if (t.risk_score or 0.0) > max_risk[key]:
                max_risk[key] = t.risk_score or 0.0

        items = [
            TopRiskItem(
                id=k,
                flagged_count=counts[k],
                flagged_spend=spend[k],
                max_risk_score=round(max_risk[k], 2),
            )
            for k in counts
        ]
        items.sort(key=lambda x: (x.flagged_count, x.flagged_spend, x.max_risk_score), reverse=True)
        return AnalyticsTopRiskOut(entity=entity, window=window, items=items[:10])

    async def system_stats(self, company_id: str) -> SystemStatsOut:
        h = int(hashlib.sha256(f"{self._seed}:{company_id}".encode()).hexdigest()[:8], 16)
        return SystemStatsOut(
            events_per_sec=round(120.0 + (h % 600) / 10.0, 1),
            p95_latency_ms=115 + (h % 55),
            consumer_lag=h % 35,
            scorer_replicas=2,
            model_version="demo",
        )
