import json
import os
import signal
import socket
import time
from datetime import UTC, datetime
from typing import Any

import orjson
import structlog
from prometheus_client import Counter, Histogram, start_http_server

from transactiq_core import (
    DEFAULT_BLOCK_THRESHOLD,
    DEFAULT_REVIEW_THRESHOLD,
    build_features,
    load_rules_from_yaml,
    score_event_rules_only,
)

log = structlog.get_logger()

TXN_SCORED_TOTAL = Counter("txn_scored_total", "Total transactions scored", ["decision"])
SCORING_LATENCY_SECONDS = Histogram("scoring_latency_seconds", "End-to-end scoring latency in seconds")
DLQ_TOTAL = Counter("dlq_total", "Total malformed events routed to DLQ")

REQUIRED_FIELDS = ("txn_id", "company_id", "employee_id", "vendor_id", "category", "amount", "occurred_at")
SETTINGS_CACHE_TTL = 60
HEARTBEAT_TTL = 30
MAX_BATCH = 200


def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )


def get_company_settings(rds: Any, company_id: str, database_url: str | None = None) -> dict[str, Any]:
    cache_key = f"settings:{company_id}"
    cached = rds.get(cache_key)
    if cached:
        try:
            raw = cached.decode("utf-8") if isinstance(cached, bytes) else cached
            return json.loads(raw)
        except Exception:
            pass

    settings = {
        "approval_limit": 10000.0,
        "review_threshold": DEFAULT_REVIEW_THRESHOLD,
        "block_threshold": DEFAULT_BLOCK_THRESHOLD,
        "timezone": "Asia/Kolkata",
    }
    if database_url:
        try:
            import psycopg

            pg_url = database_url.replace("postgresql+psycopg://", "postgresql://")
            with psycopg.connect(pg_url, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT approval_limit, review_threshold, block_threshold, timezone "
                        "FROM company_settings WHERE company_id = %s",
                        (company_id,),
                    )
                    row = cur.fetchone()
                    if row:
                        settings = {
                            "approval_limit": float(row[0]),
                            "review_threshold": float(row[1]),
                            "block_threshold": float(row[2]),
                            "timezone": str(row[3]),
                        }
        except Exception:
            pass

    rds.set(cache_key, json.dumps(settings), ex=SETTINGS_CACHE_TTL)
    return settings


def validate_raw_event(raw_bytes: bytes) -> tuple[dict[str, Any] | None, str | None]:
    try:
        ev = orjson.loads(raw_bytes)
    except Exception as exc:
        return None, f"invalid_json: {exc}"
    if not isinstance(ev, dict):
        return None, "payload_not_object"
    missing = [f for f in REQUIRED_FIELDS if ev.get(f) is None]
    if missing:
        return None, f"missing_fields: {','.join(missing)}"
    try:
        amt = float(ev["amount"])
        if amt <= 0:
            return None, "amount_must_be_positive"
    except Exception:
        return None, "invalid_amount"
    return ev, None


def process_message_batch(
    messages: list[Any],
    *,
    rds: Any,
    rules: list[Any],
    producer: Any,
    scored_topic: str = "txn.scored",
    dlq_topic: str = "txn.dlq",
    database_url: str | None = None,
    model_registry: Any | None = None,
) -> tuple[int, int]:
    """Process a micro-batch of Kafka messages.

    Returns ``(scored_count, dlq_count)``. Caller MUST commit offsets only after this
    function completes and flushes successfully.
    """
    scored_count = 0
    dlq_count = 0
    now_epoch = time.time()
    sec_bucket = int(now_epoch)

    for msg in messages:
        raw_bytes = msg.value() if hasattr(msg, "value") else msg
        if raw_bytes is None:
            raw_bytes = b""
        ev, err = validate_raw_event(raw_bytes)
        if err is not None or ev is None:
            dlq_payload = orjson.dumps(
                {
                    "error": err,
                    "raw_payload": raw_bytes.decode("utf-8", errors="replace"),
                    "failed_at": datetime.now(UTC).isoformat(),
                }
            )
            producer.produce(dlq_topic, key=b"dlq", value=dlq_payload)
            DLQ_TOTAL.inc()
            dlq_count += 1
            log.warning("scorer.dlq", error=err)
            continue

        company_id = str(ev["company_id"])
        txn_id = str(ev["txn_id"])
        comp_settings = get_company_settings(rds, company_id, database_url)

        try:
            feat_out = build_features(
                rds,
                ev,
                approval_limit=comp_settings["approval_limit"],
                timezone_name=comp_settings["timezone"],
            )
        except Exception as exc:
            log.warning(
                "scorer.feature_generation_failed",
                error_type=type(exc).__name__,
            )
            feat_out = {
                "features": {
                    "cnt_10m": 0.0,
                    "cnt_1h": 0.0,
                    "cnt_24h": 0.0,
                    "sum_1h": 0.0,
                    "amt_z": 0.0,
                    "amt_over_limit_ratio": 0.0,
                    "new_vendor": 0.0,
                    "country_changed": 0.0,
                    "hours_since_last": -1.0,
                    "hour_local": 0.0,
                    "is_weekend": 0.0,
                    "vendor_cnt_24h": 0.0,
                    "near_limit_cnt_1h": 0.0,
                    "is_round_amount": 0.0,
                    "dup_invoice": 0.0,
                },
                "vector": [0.0] * 15,
                "duplicate_event": False,
                "company_p95": None,
            }
        result = score_event_rules_only(
            ev,
            feat_out["features"],
            rules,
            review_threshold=comp_settings["review_threshold"],
            block_threshold=comp_settings["block_threshold"],
            company_p95=feat_out["company_p95"],
        )

        shadow_prediction = None
        if model_registry is not None:
            event_type = str(ev.get("event_type") or ev.get("domain") or "").lower()
            domain = None
            if "card" in event_type:
                domain = "card"
            elif "expense" in event_type:
                domain = "expense"
            elif "vendor" in event_type or "invoice" in event_type:
                domain = "invoice"
            elif "payment" in event_type:
                domain = "payment"
            ml_features = ev.get("ml_features")
            if domain is not None and isinstance(ml_features, dict):
                try:
                    shadow_prediction = model_registry.load(domain).predict(ml_features)
                except Exception as exc:
                    log.warning(
                        "scorer.ml_shadow_failed",
                        domain=domain,
                        error_type=type(exc).__name__,
                    )

        scored_at = time.time()
        ingested_at = float(ev.get("ingested_at") or scored_at)
        latency_ms = max(0, int((scored_at - ingested_at) * 1000))

        scored_event = {
            **ev,
            "ingested_at": ingested_at,
            "risk_score": result.risk_score,
            "rule_score": result.rule_score,
            "ml_score": None,
            "decision": result.decision,
            "reasons": result.reasons,
            "model_version": result.model_version,
            "scored_at": scored_at,
            "latency_ms": latency_ms,
            "score_revision": result.score_revision,
            "shadow_score": (
                shadow_prediction["fraud_probability"] if shadow_prediction is not None else None
            ),
        }
        key = f"{company_id}:{ev['employee_id']}".encode("utf-8")
        producer.produce(scored_topic, key=key, value=orjson.dumps(scored_event))

        TXN_SCORED_TOTAL.labels(decision=result.decision).inc()
        SCORING_LATENCY_SECONDS.observe(latency_ms / 1000.0)
        scored_count += 1
        log.info("scorer.scored", txn_id=txn_id, company_id=company_id, decision=result.decision, latency_ms=latency_ms)

    # Flush BEFORE caller commits offsets
    producer.flush(10.0)

    if scored_count > 0:
        pipe = rds.pipeline(transaction=False)
        pipe.incrby(f"eps:{sec_bucket}", scored_count)
        pipe.expire(f"eps:{sec_bucket}", 120)
        pipe.execute()

    return scored_count, dlq_count


def run_worker() -> None:
    _configure_logging()
    import redis
    from confluent_kafka import Consumer, Producer

    brokers = os.environ.get("KAFKA", "redpanda:9092")
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379")
    database_url = os.environ.get("DATABASE_URL")
    rules_path = os.environ.get("RULES_CONFIG", "services/scorer/rules.yaml")
    metrics_port = int(os.environ.get("METRICS_PORT", "9102"))
    worker_id = f"{socket.gethostname()}-{os.getpid()}"

    try:
        start_http_server(metrics_port)
    except Exception:
        log.warning("scorer.metrics_server_failed", port=metrics_port)

    rules = load_rules_from_yaml(rules_path)
    rds = redis.Redis.from_url(redis_url, decode_responses=False)
    model_registry = None
    try:
        from ml.inference.predictors import ModelRegistry

        model_registry = ModelRegistry(
            "/app/ML_Model_Artifcats",
            "/app/custom-dataset/custom-dataset/data/splits",
        )
    except Exception as exc:
        log.warning("scorer.ml_registry_unavailable", error_type=type(exc).__name__)
    producer = Producer({"bootstrap.servers": brokers, "linger.ms": 5, "acks": "1"})
    consumer = Consumer(
        {
            "bootstrap.servers": brokers,
            "group.id": "scorer",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "partition.assignment.strategy": "cooperative-sticky",
        }
    )
    consumer.subscribe(["txn.raw"])

    stopping = False

    def _handle_sig(_sig, _frame) -> None:
        nonlocal stopping
        stopping = True
        log.info("scorer.shutdown_requested", worker_id=worker_id)

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    last_hb = 0.0
    log.info("scorer.started", worker_id=worker_id, broker=brokers)
    try:
        while not stopping:
            now = time.time()
            if now - last_hb >= 3.0:
                rds.set(f"hb:scorer:{worker_id}", f"{now:.3f}", ex=HEARTBEAT_TTL)
                last_hb = now

            msgs = consumer.consume(num_messages=MAX_BATCH, timeout=0.5)
            if not msgs:
                continue
            valid_msgs = [m for m in msgs if m.error() is None]
            if not valid_msgs:
                continue

            process_message_batch(
                valid_msgs,
                rds=rds,
                rules=rules,
                producer=producer,
                database_url=database_url,
                model_registry=model_registry,
            )
            consumer.commit(asynchronous=False)
    finally:
        producer.flush(10.0)
        consumer.close()
        rds.delete(f"hb:scorer:{worker_id}")
        log.info("scorer.stopped", worker_id=worker_id)


if __name__ == "__main__":
    run_worker()
