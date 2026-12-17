from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Money, Window


class DecisionMix(BaseModel):
    APPROVE: int
    REVIEW: int
    BLOCK: int


class AnalyticsSummaryOut(BaseModel):
    window: Window
    events: int
    flagged: int
    flagged_pct: float
    open_alerts: int
    p95_latency_ms: int
    decision_mix: DecisionMix


class TimeseriesPoint(BaseModel):
    t: datetime
    events: int
    flagged: int
    p95_latency_ms: int


class AnalyticsTimeseriesOut(BaseModel):
    window: Window
    bucket: Literal["5m", "hour", "6h"]
    points: list[TimeseriesPoint]


class CategoryBreakdownItem(BaseModel):
    category: str
    events: int
    flagged: int
    flagged_spend: Money


class AnalyticsByCategoryOut(BaseModel):
    window: Window
    items: list[CategoryBreakdownItem]


class TopRiskItem(BaseModel):
    id: str
    flagged_count: int
    flagged_spend: Money
    max_risk_score: float


class AnalyticsTopRiskOut(BaseModel):
    entity: Literal["employee", "vendor"]
    window: Window
    items: list[TopRiskItem]
