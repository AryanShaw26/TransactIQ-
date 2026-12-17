import pytest
from httpx import ASGITransport, AsyncClient

from app.deps import require_finance_or_admin
from app.main import create_app


@pytest.mark.asyncio
async def test_unauthenticated_returns_401_error_shape() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/v1/transactions")
    assert res.status_code == 401
    body = res.json()
    assert body["error"]["code"] == "unauthorized"
    assert body["error"]["request_id"]
    assert res.headers["x-request-id"] == body["error"]["request_id"]


@pytest.mark.asyncio
async def test_csrf_guard_and_unknown_field_validation() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_ref = await client.post("/v1/auth/refresh")
        assert r_ref.status_code == 403
        assert r_ref.json()["error"]["code"] == "forbidden"
        assert r_ref.json()["error"]["request_id"] == r_ref.headers["x-request-id"]

        r_unk = await client.post(
            "/v1/auth/login", json={"email": "a@b.com", "password": "secret", "extra": 1}
        )
        assert r_unk.status_code == 422
        assert r_unk.json()["error"]["code"] == "validation_error"
        assert r_unk.json()["error"]["request_id"] == r_unk.headers["x-request-id"]


@pytest.mark.asyncio
async def test_cors_rejects_unlisted_origin() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.options(
            "/v1/auth/login",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
    assert "access-control-allow-origin" not in res.headers


@pytest.mark.asyncio
async def test_data_routes_contract_and_header(demo_org_admin) -> None:
    app = create_app()
    app.dependency_overrides[require_finance_or_admin] = lambda: demo_org_admin
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            txns = await client.get("/v1/transactions?limit=5")
            assert txns.status_code == 200
            assert txns.headers["x-data-source"] == "demo"
            data = txns.json()
            assert len(data["items"]) == 5
            assert isinstance(data["items"][0]["amount"], str)
            assert "." in data["items"][0]["amount"]

            txn_id = data["items"][0]["txn_id"]
            detail = await client.get(f"/v1/transactions/{txn_id}")
            assert detail.status_code == 200

            missing = await client.get("/v1/transactions/00000000-0000-0000-0000-000000000000")
            assert missing.status_code == 404
            assert missing.json()["error"]["code"] == "not_found"

            alerts = await client.get("/v1/alerts?status=OPEN&limit=5")
            assert alerts.status_code == 200
            assert alerts.headers["x-data-source"] == "demo"
            aid = alerts.json()["items"][0]["alert_id"]

            patched = await client.patch(
                f"/v1/alerts/{aid}",
                json={"status": "CONFIRMED_FRAUD", "note": "Looks fraudulent"},
            )
            assert patched.status_code == 200
            assert patched.json()["status"] == "CONFIRMED_FRAUD"

            summary = await client.get("/v1/analytics/summary?window=24h")
            assert summary.status_code == 200
            assert "decision_mix" in summary.json()

            ts = await client.get("/v1/analytics/timeseries?window=24h")
            assert ts.status_code == 200
            assert ts.json()["bucket"] == "hour"

            by_cat = await client.get("/v1/analytics/by-category?window=7d")
            assert by_cat.status_code == 200

            top = await client.get("/v1/analytics/top-risk?entity=employee&window=7d")
            assert top.status_code == 200

            stats = await client.get("/v1/system/stats")
            assert stats.status_code == 200
            assert stats.json()["model_version"] == "demo"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_company_data_routes_hide_other_tenants(demo_org_admin, other_org_admin) -> None:
    app = create_app()
    app.dependency_overrides[require_finance_or_admin] = lambda: demo_org_admin
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            txn_page = await client.get("/v1/transactions?limit=1")
            alert_page = await client.get("/v1/alerts?status=OPEN&limit=1")
            txn_id = txn_page.json()["items"][0]["txn_id"]
            alert_id = alert_page.json()["items"][0]["alert_id"]

            app.dependency_overrides[require_finance_or_admin] = lambda: other_org_admin
            other_txn = await client.get(f"/v1/transactions/{txn_id}")
            other_alert = await client.patch(
                f"/v1/alerts/{alert_id}",
                json={"status": "FALSE_POSITIVE", "note": "Cross-tenant attempt"},
            )

        assert other_txn.status_code == 404
        assert other_alert.status_code == 404
        assert other_txn.json()["error"]["code"] == "not_found"
        assert other_alert.json()["error"]["code"] == "not_found"
    finally:
        app.dependency_overrides.clear()
