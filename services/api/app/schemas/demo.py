from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import StrictRequest

AttackType = Literal["split", "duplicate", "travel", "burst"]


class DemoStreamRequest(StrictRequest):
    action: Literal["start", "stop", "status"] = "start"
    rate: int = Field(default=50, ge=50, le=2000)
    fraud_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    seed: int | None = None


class DemoAttackOut(BaseModel):
    attack_type: AttackType
    employee_id: str
    sent: int
    txn_ids: list[str]


class DemoStreamOut(BaseModel):
    running: bool
    rate: int
    fraud_rate: float
    sent_total: int
