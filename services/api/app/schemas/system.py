from pydantic import BaseModel


class HealthOut(BaseModel):
    status: str
    version: str
    database: str


class SystemStatsOut(BaseModel):
    events_per_sec: float
    p95_latency_ms: int
    consumer_lag: int
    scorer_replicas: int
    model_version: str
