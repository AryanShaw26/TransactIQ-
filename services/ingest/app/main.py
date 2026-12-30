import hashlib
import os
import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import Protocol
from uuid import uuid4

import orjson
from fastapi import Depends, FastAPI, Header, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import IngestAcceptedOut, TransactionBatchIn, TransactionEventIn

request_id_ctx: ContextVar[str | None] = ContextVar("ingest_request_id", default=None)

TXN_INGESTED_TOTAL = Counter(
    "txn_ingested_total",
    "Total transactions accepted and published to txn.raw",
)


class EventProducer(Protocol):
    def publish(self, topic: str, key: bytes, value: bytes) -> None: ...
    def flush(self, timeout: float = 5.0) -> int: ...


class KafkaEventProducer:
    def __init__(self, brokers: str) -> None:
        from confluent_kafka import Producer

        kafka_config: dict[str, object] = {
            "bootstrap.servers": brokers,
            "linger.ms": 5,
            "batch.num.messages": 1000,
            "queue.buffering.max.messages": 100000,
            "compression.type": "lz4",
            "acks": "1",
        }
        security_protocol = os.environ.get("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT").upper()
        kafka_config["security.protocol"] = security_protocol
        if security_protocol != "PLAINTEXT":
            kafka_config["sasl.mechanism"] = os.environ.get("KAFKA_SASL_MECHANISM", "PLAIN")
            kafka_config["sasl.username"] = os.environ.get("KAFKA_SASL_USERNAME")
            kafka_config["sasl.password"] = os.environ.get("KAFKA_SASL_PASSWORD")
            ca_location = os.environ.get("KAFKA_SSL_CA_LOCATION")
            if ca_location:
                kafka_config["ssl.ca.location"] = ca_location
        self._producer = Producer(kafka_config)
        self._last_error: str | None = None

    def _on_delivery(self, err, _msg) -> None:
        if err is not None:
            self._last_error = str(err)

    def publish(self, topic: str, key: bytes, value: bytes) -> None:
        self._producer.produce(topic, key=key, value=value, on_delivery=self._on_delivery)
        self._producer.poll(0)

    def flush(self, timeout: float = 5.0) -> int:
        self._last_error = None
        remaining = self._producer.flush(timeout)
        if self._last_error:
            raise RuntimeError(self._last_error)
        return remaining


class ApiKeyResolver:
    def __init__(self, redis_url: str, database_url: str | None = None) -> None:
        self._redis_url = redis_url
        self._database_url = database_url
        self._redis = None

    def _get_redis(self):
        if self._redis is None:
            import redis

            self._redis = redis.Redis.from_url(
                self._redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
            )
        return self._redis

    def resolve(self, raw_key: str) -> str | None:
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        try:
            company_id = self._get_redis().get(f"apikey:{key_hash}")
            if company_id:
                return str(company_id)
        except Exception:
            pass

        if not self._database_url:
            return None

        try:
            import psycopg

            pg_url = self._database_url.replace("postgresql+psycopg://", "postgresql://")
            with psycopg.connect(pg_url, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT company_id FROM api_keys WHERE key_hash = %s AND revoked_at IS NULL",
                        (key_hash,),
                    )
                    row = cur.fetchone()
                    if row:
                        company_id = str(row[0])
                        try:
                            self._get_redis().set(f"apikey:{key_hash}", company_id)
                        except Exception:
                            pass
                        return company_id
        except Exception:
            return None
        return None


def _error_response(http_status: int, code: str, message: str, details: list[dict] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": request_id_ctx.get(None),
            }
        },
    )


def _serialize_event(ev: TransactionEventIn, company_id: str, ingested_at: float) -> bytes:
    domain = ev.domain or ("vendor_invoice" if ev.channel == "invoice" else ev.channel)
    if domain == "reimbursement":
        domain = "expense"
    if domain == "payroll":
        domain = "payment"
    payload = {
        "txn_id": str(ev.txn_id),
        "company_id": company_id,
        "employee_id": ev.employee_id,
        "vendor_id": ev.vendor_id,
        "category": ev.category,
        "amount": format(ev.amount, ".2f"),
        "currency": ev.currency,
        "country": ev.country,
        "channel": ev.channel,
        "domain": domain,
        "invoice_no": ev.invoice_no,
        "invoice_id": ev.invoice_id,
        "invoice_number": ev.invoice_number,
        "vendor_onboarding_date": ev.vendor_onboarding_date.isoformat() if ev.vendor_onboarding_date else None,
        "invoice_item_count": ev.invoice_item_count,
        "invoice_total_quantity": str(ev.invoice_total_quantity) if ev.invoice_total_quantity is not None else None,
        "invoice_line_items": [
            {
                "quantity": str(item.quantity),
                "unit_price": str(item.unit_price),
                "line_total": str(item.line_total),
            }
            for item in (ev.invoice_line_items or [])
        ],
        "invoice_total": str(ev.invoice_total) if ev.invoice_total is not None else None,
        "occurred_at": ev.occurred_at.isoformat(),
        "approver_id": ev.approver_id,
        "vendor_gstin": ev.vendor_gstin,
        "vendor_account_hash": ev.vendor_account_hash,
        "receipt_id": str(ev.receipt_id) if ev.receipt_id else None,
        "ingested_at": ingested_at,
    }
    return orjson.dumps(payload)


def create_app(
    *,
    producer: EventProducer | None = None,
    key_resolver: Callable[[str], str | None] | None = None,
    raw_topic: str = "txn.raw",
) -> FastAPI:
    app = FastAPI(title="TransactIQ Ingest Service", version="2.0.0-2a")

    kafka_brokers = os.environ.get("KAFKA", "redpanda:9092")
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379")
    database_url = os.environ.get("DATABASE_URL")

    state_producer: dict[str, EventProducer | None] = {"instance": producer}
    default_resolver = ApiKeyResolver(redis_url, database_url) if key_resolver is None else None

    def get_producer() -> EventProducer:
        if state_producer["instance"] is None:
            state_producer["instance"] = KafkaEventProducer(kafka_brokers)
        return state_producer["instance"]

    def get_company_id(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> str:
        if not x_api_key:
            raise StarletteHTTPException(status_code=401, detail="Missing API key.")
        fn = key_resolver if key_resolver is not None else default_resolver.resolve  # type: ignore[union-attr]
        company_id = fn(x_api_key)
        if not company_id:
            raise StarletteHTTPException(status_code=401, detail="Invalid or revoked API key.")
        return company_id

    @app.middleware("http")
    async def request_id_mw(request: Request, call_next) -> Response:
        req_id = request.headers.get("x-request-id") or str(uuid4())
        tok = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(tok)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in err.get("loc", [])[1:]), "message": err.get("msg", "Invalid")}
            for err in exc.errors()
        ]
        return _error_response(422, "validation_error", "Validation failed.", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {401: "unauthorized", 403: "forbidden", 404: "not_found", 422: "validation_error", 503: "unavailable"}
        return _error_response(exc.status_code, code_map.get(exc.status_code, "unavailable"), str(exc.detail))

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ingest", "version": "2.0.0-2a"}

    @app.get("/metrics")
    async def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)

    def _publish_events(events: list[TransactionEventIn], company_id: str) -> IngestAcceptedOut:
        for ev in events:
            if ev.company_id is not None and ev.company_id != company_id:
                raise StarletteHTTPException(
                    status_code=422,
                    detail="Payload company_id does not match API key tenant.",
                )

        now_epoch = time.time()
        try:
            prod = get_producer()
            for ev in events:
                if ev.domain == "vendor_invoice" or ev.channel == "invoice":
                    key = (
                        f"{company_id}:{ev.vendor_id}:{ev.occurred_at.isoformat()}"
                    ).encode("utf-8")
                else:
                    key = f"{company_id}:{ev.employee_id}".encode("utf-8")
                prod.publish(raw_topic, key, _serialize_event(ev, company_id, now_epoch))
            remaining = prod.flush(5.0)
            if remaining > 0:
                raise StarletteHTTPException(status_code=503, detail="Broker flush incomplete.")
        except StarletteHTTPException:
            raise
        except Exception as exc:
            raise StarletteHTTPException(
                status_code=503, detail="Event broker unavailable."
            ) from exc

        TXN_INGESTED_TOTAL.inc(len(events))
        return IngestAcceptedOut(accepted=len(events), txn_ids=[ev.txn_id for ev in events])

    @app.post(
        "/v1/transactions",
        response_model=IngestAcceptedOut,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def ingest_one(
        body: TransactionEventIn,
        company_id: str = Depends(get_company_id),
    ) -> IngestAcceptedOut:
        return _publish_events([body], company_id)

    @app.post(
        "/v1/transactions/batch",
        response_model=IngestAcceptedOut,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def ingest_batch(
        body: TransactionBatchIn,
        company_id: str = Depends(get_company_id),
    ) -> IngestAcceptedOut:
        return _publish_events(body.items, company_id)

    return app


app = create_app()
