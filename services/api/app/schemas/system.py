from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str
    version: str
    database: str


class SystemStatsOut(BaseModel):
    events_per_sec: float | None = None
    p95_latency_ms: int | None = None
    consumer_lag: int | None = None
    scorer_replicas: int | None = None
    model_version: str
    review_threshold: float | None = None
    block_threshold: float | None = None
    heartbeat_age_s: float | None = None
    stats_available: bool = True
    lag_available: bool = True
