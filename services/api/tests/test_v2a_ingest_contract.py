import importlib.util
import sys
import types
from uuid import uuid4

import pytest
import orjson
from httpx import ASGITransport, AsyncClient

from tests.root_helper import find_repo_root

ROOT = find_repo_root(__file__)
INGEST_DIR = ROOT / "services" / "ingest"


def _load_ingest_create_app():
    pkg = types.ModuleType("ingest_app")
    pkg.__path__ = [str(INGEST_DIR / "app")]
    sys.modules["ingest_app"] = pkg

    # Temporarily map "app" only for loading ingest modules
    saved_app = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
    for k in list(saved_app):
        del sys.modules[k]
    try:
        sys.modules["app"] = pkg
        spec_s = importlib.util.spec_from_file_location("app.schemas", INGEST_DIR / "app" / "schemas.py")
        mod_s = importlib.util.module_from_spec(spec_s)
        sys.modules["app.schemas"] = mod_s
        spec_s.loader.exec_module(mod_s)

        spec_m = importlib.util.spec_from_file_location("app.main", INGEST_DIR / "app" / "main.py")
        mod_m = importlib.util.module_from_spec(spec_m)
        sys.modules["app.main"] = mod_m
        spec_m.loader.exec_module(mod_m)
        return mod_m.create_app
    finally:
        for k in list(sys.modules):
            if k == "app" or k.startswith("app."):
                del sys.modules[k]
        sys.modules.update(saved_app)


create_ingest_app = _load_ingest_create_app()


class FakeProducer:
    def __init__(self, fail_flush: bool = False) -> None:
        self.published: list[tuple[str, bytes, bytes]] = []
        self.fail_flush = fail_flush

    def publish(self, topic: str, key: bytes, value: bytes) -> None:
        self.published.append((topic, key, value))

    def flush(self, timeout: float = 5.0) -> int:
        if self.fail_flush:
            raise RuntimeError("broker down")
        return 0


def _sample_event(**overrides):
    ev = {
        "txn_id": str(uuid4()),
        "employee_id": "E-0001",
        "vendor_id": "V-0001",
        "category": "travel",
        "amount": "1500.00",
        "occurred_at": "2026-12-16T06:00:00Z",
    }
    ev.update(overrides)
    return ev


def _vendor_invoice_event():
    return _sample_event(
        channel="invoice",
        domain="vendor_invoice",
        category="vendor_invoice",
        vendor_id="V-INV-001",
        invoice_id="INV-001",
        invoice_number="SYN-INV-00000001",
        vendor_onboarding_date="2025-12-01T00:00:00Z",
        invoice_item_count=2,
        invoice_total_quantity="3",
        invoice_line_items=[
            {
                "quantity": "1",
                "unit_price": "100.00",
                "line_total": "100.00",
            },
            {
                "quantity": "2",
                "unit_price": "50.00",
                "line_total": "100.00",
            },
        ],
        invoice_total="200.00",
    )


@pytest.mark.asyncio
async def test_ingest_contract_validation_auth_and_broker_failure() -> None:
    prod = FakeProducer()
    resolver = lambda k: "acme-demo" if k == "valid-key" else None
    app = create_ingest_app(producer=prod, key_resolver=resolver)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://ingest") as client:
        r_no_key = await client.post("/v1/transactions", json=_sample_event())
        assert r_no_key.status_code == 401
        assert r_no_key.json()["error"]["code"] == "unauthorized"

        r_bad_key = await client.post("/v1/transactions", json=_sample_event(), headers={"X-API-Key": "revoked"})
        assert r_bad_key.status_code == 401

        r_mismatch = await client.post(
            "/v1/transactions",
            json=_sample_event(company_id="globex-corp"),
            headers={"X-API-Key": "valid-key"},
        )
        assert r_mismatch.status_code == 422

        ev = _sample_event()
        r_ok = await client.post("/v1/transactions", json=ev, headers={"X-API-Key": "valid-key"})
        assert r_ok.status_code == 202
        assert r_ok.json()["accepted"] == 1
        assert prod.published[0][0] == "txn.raw"
        assert prod.published[0][1] == b"acme-demo:E-0001"

        r_big = await client.post(
            "/v1/transactions/batch",
            json={"items": [_sample_event() for _ in range(501)]},
            headers={"X-API-Key": "valid-key"},
        )
        assert r_big.status_code == 422

        r_batch = await client.post(
            "/v1/transactions/batch",
            json={"items": [_sample_event() for _ in range(500)]},
            headers={"X-API-Key": "valid-key"},
        )
        assert r_batch.status_code == 202
        assert r_batch.json()["accepted"] == 500

        r_met = await client.get("/metrics")
        assert r_met.status_code == 200
        assert "txn_ingested_total" in r_met.text
        assert 'company_id="' not in r_met.text

    down_app = create_ingest_app(producer=FakeProducer(fail_flush=True), key_resolver=resolver)
    async with AsyncClient(transport=ASGITransport(app=down_app), base_url="http://ingest") as client:
        r_503 = await client.post("/v1/transactions", json=_sample_event(), headers={"X-API-Key": "valid-key"})
        assert r_503.status_code == 503
        assert r_503.json()["error"]["code"] == "unavailable"


@pytest.mark.asyncio
async def test_vendor_invoice_domain_payload_validation_and_tenant_identity() -> None:
    prod = FakeProducer()
    resolver = lambda k: "acme-demo" if k == "valid-key" else None
    app = create_ingest_app(producer=prod, key_resolver=resolver)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://ingest") as client:
        valid = _vendor_invoice_event()
        r_valid = await client.post(
            "/v1/transactions",
            json=valid,
            headers={"X-API-Key": "valid-key"},
        )
        assert r_valid.status_code == 202
        payload = orjson.loads(prod.published[0][2])
        assert payload["company_id"] == "acme-demo"
        assert payload["domain"] == "vendor_invoice"
        assert payload["invoice_number"] == "SYN-INV-00000001"
        assert len(payload["invoice_line_items"]) == 2
        assert prod.published[0][1].startswith(b"acme-demo:V-INV-001:")
        expected_key = b"acme-demo:V-INV-001:2026-12-16T06:00:00+00:00"
        assert prod.published[0][1] == expected_key

        peers = [_vendor_invoice_event(), _vendor_invoice_event()]
        peer_batch = await client.post(
            "/v1/transactions/batch",
            json={"items": peers},
            headers={"X-API-Key": "valid-key"},
        )
        assert peer_batch.status_code == 202
        assert prod.published[-2][1] == expected_key
        assert prod.published[-1][1] == expected_key

        malformed = _vendor_invoice_event()
        malformed["invoice_total"] = "999.00"
        r_malformed = await client.post(
            "/v1/transactions",
            json=malformed,
            headers={"X-API-Key": "valid-key"},
        )
        assert r_malformed.status_code == 422

        mismatch = _vendor_invoice_event()
        mismatch["company_id"] = "globex-corp"
        r_mismatch = await client.post(
            "/v1/transactions",
            json=mismatch,
            headers={"X-API-Key": "valid-key"},
        )
        assert r_mismatch.status_code == 422

        legacy = _vendor_invoice_event()
        legacy.pop("invoice_id")
        legacy.pop("invoice_number")
        legacy.pop("vendor_onboarding_date")
        legacy.pop("invoice_line_items")
        legacy.pop("invoice_total")
        legacy.pop("domain")
        r_legacy = await client.post(
            "/v1/transactions",
            json=legacy,
            headers={"X-API-Key": "valid-key"},
        )
        assert r_legacy.status_code == 202
