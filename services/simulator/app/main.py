import asyncio
import os
import random
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from app.generators import AttackType, build_attack_events, build_normal_event


class StreamRequest(BaseModel):
    action: Literal["start", "stop", "status"] = "start"
    rate: int = Field(default=50, ge=50, le=2000)
    fraud_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    seed: int | None = None
    api_key: str | None = None


class AttackResponse(BaseModel):
    attack_type: AttackType
    employee_id: str
    sent: int
    txn_ids: list[str]


class StreamStatusResponse(BaseModel):
    running: bool
    rate: int
    fraud_rate: float
    sent_total: int


def create_app() -> FastAPI:
    app = FastAPI(title="TransactIQ Simulator Service", version="2.0.0-2a")

    ingest_url = os.environ.get("INGEST_URL", "http://ingest:8000").rstrip("/")
    default_seed = int(os.environ.get("SIM_SEED", "42"))
    default_api_key = os.environ.get("SEED_API_KEY", "")

    state: dict = {
        "running": False,
        "rate": 50,
        "fraud_rate": 0.05,
        "sent_total": 0,
        "task": None,
        "rng": random.Random(default_seed),
    }

    async def _send_batch(events: list[dict], api_key: str) -> list[str]:
        if not api_key:
            raise HTTPException(status_code=400, detail="Simulator API key is not configured.")
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{ingest_url}/v1/transactions/batch",
                json={"items": events},
                headers={"X-API-Key": api_key},
            )
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"Ingest returned {resp.status_code}.")
        data = resp.json()
        return data.get("txn_ids", [e["txn_id"] for e in events])

    async def _stream_loop(rate: int, fraud_rate: float, rng: random.Random, api_key: str) -> None:
        batch_size = min(max(rate // 4, 1), 500)
        interval = batch_size / max(rate, 1)
        attack_choices: list[AttackType] = ["split", "duplicate", "travel", "burst"]
        try:
            while state["running"]:
                events: list[dict] = []
                while len(events) < batch_size:
                    if rng.random() < fraud_rate:
                        _, atk = build_attack_events(rng.choice(attack_choices), rng)
                        events.extend(atk)
                    else:
                        events.append(build_normal_event(rng))
                events = events[:500]
                try:
                    ids = await _send_batch(events, api_key)
                    state["sent_total"] += len(ids)
                except Exception:
                    pass
                await asyncio.sleep(max(interval, 0.05))
        except asyncio.CancelledError:
            pass

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "simulator", "version": "2.0.0-2a"}

    @app.post("/attack", response_model=AttackResponse)
    async def trigger_attack(
        type: AttackType = Query(...),
        seed: int | None = Query(default=None),
        approval_limit: float = Query(default=10000.0, gt=0),
        api_key: str | None = Query(default=None),
    ) -> AttackResponse:
        rng = random.Random(seed) if seed is not None else state["rng"]
        emp, events = build_attack_events(type, rng, approval_limit=approval_limit)
        txn_ids = await _send_batch(events, api_key or default_api_key)
        state["sent_total"] += len(txn_ids)
        return AttackResponse(attack_type=type, employee_id=emp, sent=len(txn_ids), txn_ids=txn_ids)

    @app.post("/stream", response_model=StreamStatusResponse)
    async def control_stream(body: StreamRequest) -> StreamStatusResponse:
        if body.action == "stop":
            state["running"] = False
            task = state["task"]
            if task and not task.done():
                task.cancel()
            state["task"] = None
        elif body.action == "start":
            if state["running"] and state["task"] and not state["task"].done():
                state["task"].cancel()
            state["running"] = True
            state["rate"] = body.rate
            state["fraud_rate"] = body.fraud_rate
            rng = random.Random(body.seed if body.seed is not None else default_seed)
            key = body.api_key or default_api_key
            state["task"] = asyncio.create_task(_stream_loop(body.rate, body.fraud_rate, rng, key))
        return StreamStatusResponse(
            running=state["running"],
            rate=state["rate"],
            fraud_rate=state["fraud_rate"],
            sent_total=state["sent_total"],
        )

    return app


app = create_app()
