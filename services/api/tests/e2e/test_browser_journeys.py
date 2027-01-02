import secrets
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from playwright.sync_api import expect

API_URL = "http://localhost:8001"
INGEST_URL = "http://localhost:8000"
FRONTEND_URL = "http://localhost:5173"


pytestmark = pytest.mark.e2e


def login(page, email: str, password: str) -> None:
    page.goto(f"{FRONTEND_URL}/login")
    page.get_by_label("Email").fill(email)
    page.locator('input[autocomplete="current-password"]').fill(password)
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(lambda url: "/login" not in url, timeout=30_000)


def test_app_loading_navigation_and_protected_route(page) -> None:
    console_errors: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

    page.goto(FRONTEND_URL)
    expect(page).to_have_title("TransactIQ")
    page.goto(f"{FRONTEND_URL}/app/transactions")
    page.wait_for_url("**/login?**")
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    assert not [
        error
        for error in console_errors
        if "401" not in error and "favicon" not in error.lower()
    ]


def test_invalid_login_and_seeded_login_session_logout(page, seeded_acme) -> None:
    page.goto(f"{FRONTEND_URL}/login")
    page.get_by_label("Email").fill("invalid@example.com")
    page.locator('input[autocomplete="current-password"]').fill("Not-The-Password!")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_text("Invalid email or password.", exact=True)).to_be_visible()

    login(page, seeded_acme["email"], seeded_acme["password"])
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()

    page.get_by_label("User menu").click()
    page.get_by_role("menuitem", name="Log out").click()
    page.wait_for_url("**/login")
    page.goto(f"{FRONTEND_URL}/app")
    page.wait_for_url("**/login?**")


def test_registration_creates_live_tenant_and_database_record(page, postgres_conn) -> None:
    tag = secrets.token_hex(5)
    email = f"e2e-register-{tag}@example.com"
    password = f"E2e-Register-{secrets.token_hex(8)}!"
    company_name = f"E2E Registration {tag}"

    page.goto(f"{FRONTEND_URL}/register")
    page.get_by_label("Full name").fill("E2E Browser User")
    page.get_by_label("Work email").fill(email)
    page.get_by_label("Company name").fill(company_name)
    page.locator('input[autocomplete="new-password"]').fill(password)
    page.get_by_role("button", name="Create account").click()
    page.wait_for_url("**/app")
    expect(page.get_by_text(company_name, exact=True)).to_be_visible()

    with postgres_conn.cursor() as cur:
        cur.execute(
            "SELECT c.company_id, u.email FROM companies c JOIN users u ON u.company_id = c.company_id WHERE u.email = %s",
            (email,),
        )
        row = cur.fetchone()
    assert row is not None

    company_id = row[0]
    with postgres_conn.cursor() as cur:
        cur.execute("DELETE FROM companies WHERE company_id = %s", (company_id,))
    postgres_conn.commit()


def test_normal_transaction_and_alert_ui(page, postgres_conn, synthetic_tenant, synthetic_transaction) -> None:
    txn_id, persisted = synthetic_transaction
    assert persisted["decision"] in ("APPROVE", "REVIEW", "BLOCK")
    assert persisted["model_version"] == "rules-only"

    login(page, synthetic_tenant["email"], synthetic_tenant["password"])
    page.get_by_role("link", name="Transactions").click()
    page.wait_for_url("**/app/transactions")
    page.get_by_label("Search").fill(txn_id)

    expect(page.get_by_text(txn_id[:8] + "…", exact=True)).to_be_visible(timeout=20_000)
    page.get_by_text(txn_id[:8] + "…", exact=True).click()
    expect(page.get_by_text("Rules-only", exact=False)).to_be_visible(timeout=20_000)


def test_r1_duplicate_invoice_full_stack(page, seeded_acme, e2e_env, postgres_conn) -> None:
    api_key = e2e_env.get("SEED_API_KEY")
    if not api_key:
        pytest.skip("SEED_API_KEY is unavailable")

    tag = secrets.token_hex(5).upper()
    invoice = f"INV-E2E-PW-{tag}"
    ids = [str(uuid4()), str(uuid4())]
    now = datetime.now(UTC)

    with httpx.Client(timeout=10) as client:
        for index, txn_id in enumerate(ids):
            response = client.post(
                f"{INGEST_URL}/v1/transactions",
                json={
                    "txn_id": txn_id,
                    "employee_id": f"E-PW-R1-{tag}",
                    "vendor_id": f"V-PW-R1-{tag}",
                    "category": "office",
                    "amount": "2500.00",
                    "country": "IN",
                    "channel": "card",
                    "invoice_no": invoice if index == 0 else invoice.lower(),
                    "occurred_at": (now if index == 0 else now).isoformat(),
                },
                headers={"X-API-Key": api_key},
            )
            assert response.status_code == 202
            time.sleep(0.35)

    deadline = time.time() + 20
    duplicate = None
    while time.time() < deadline:
        with postgres_conn.cursor() as cur:
            cur.execute(
                "SELECT decision, risk_score, reasons FROM transactions WHERE txn_id = %s::uuid",
                (ids[1],),
            )
            duplicate = cur.fetchone()
        if duplicate:
            break
        time.sleep(0.25)
    assert duplicate is not None
    assert duplicate[0] == "BLOCK"
    assert duplicate[1] >= 0.80

    codes = [reason["code"] for reason in (duplicate[2] or [])]
    assert "R1_duplicate_invoice" in codes

    login(page, seeded_acme["email"], seeded_acme["password"])
    page.get_by_role("link", name="Alerts", exact=True).click()
    page.wait_for_url("**/app/alerts")
    expect(page.get_by_text("HIGH", exact=True).first).to_be_visible(timeout=20_000)

    with postgres_conn.cursor() as cur:
        cur.execute(
            "DELETE FROM transactions WHERE txn_id = ANY(%s::uuid[])",
            ([ids[0], ids[1]],),
        )
    postgres_conn.commit()


def test_r3_velocity_full_stack(page, seeded_acme, e2e_env, postgres_conn) -> None:
    api_key = e2e_env.get("SEED_API_KEY")
    if not api_key:
        pytest.skip("SEED_API_KEY is unavailable")

    tag = secrets.token_hex(5).upper()
    ids = [str(uuid4()) for _ in range(6)]
    now = datetime.now(UTC)

    with httpx.Client(timeout=10) as client:
        for index, txn_id in enumerate(ids):
            response = client.post(
                f"{INGEST_URL}/v1/transactions",
                json={
                    "txn_id": txn_id,
                    "employee_id": f"E-PW-R3-{tag}",
                    "vendor_id": f"V-PW-R3-{index}",
                    "category": "meals",
                    "amount": f"{400 + index * 10}.00",
                    "country": "IN",
                    "channel": "card",
                    "occurred_at": (now + timedelta(seconds=index * 20)).isoformat(),
                },
                headers={"X-API-Key": api_key},
            )
            assert response.status_code == 202
            time.sleep(0.35)

    deadline = time.time() + 20
    result = None
    while time.time() < deadline:
        with postgres_conn.cursor() as cur:
            cur.execute(
                "SELECT decision, risk_score, reasons FROM transactions WHERE txn_id = %s::uuid",
                (ids[-1],),
            )
            result = cur.fetchone()
        if result:
            break
        time.sleep(0.25)
    assert result is not None
    assert result[0] == "REVIEW"
    assert "R3_velocity_burst" in [reason["code"] for reason in (result[2] or [])]

    login(page, seeded_acme["email"], seeded_acme["password"])
    page.get_by_role("link", name="Transactions", exact=True).click()
    page.wait_for_url("**/app/transactions")
    page.get_by_label("Search").fill(ids[-1])
    expect(page.get_by_text(ids[-1][:8] + "…", exact=True)).to_be_visible(timeout=20_000)

    with postgres_conn.cursor() as cur:
        cur.execute("DELETE FROM transactions WHERE txn_id = ANY(%s::uuid[])", (ids,))
    postgres_conn.commit()


def test_r5_impossible_travel_full_stack(page, seeded_acme, e2e_env, postgres_conn) -> None:
    api_key = e2e_env.get("SEED_API_KEY")
    if not api_key:
        pytest.skip("SEED_API_KEY is unavailable")

    tag = secrets.token_hex(5).upper()
    ids = [str(uuid4()), str(uuid4())]
    now = datetime.now(UTC)

    with httpx.Client(timeout=10) as client:
        first = client.post(
            f"{INGEST_URL}/v1/transactions",
            json={
                "txn_id": ids[0],
                "employee_id": f"E-PW-R5-{tag}",
                "vendor_id": f"V-PW-R5-1-{tag}",
                "category": "travel",
                "amount": "3200.00",
                "country": "IN",
                "channel": "card",
                "occurred_at": now.isoformat(),
            },
            headers={"X-API-Key": api_key},
        )
        assert first.status_code == 202
        time.sleep(0.35)

        second = client.post(
            f"{INGEST_URL}/v1/transactions",
            json={
                "txn_id": ids[1],
                "employee_id": f"E-PW-R5-{tag}",
                "vendor_id": f"V-PW-R5-2-{tag}",
                "category": "travel",
                "amount": "3800.00",
                "country": "SG",
                "channel": "card",
                "occurred_at": (now + timedelta(minutes=45)).isoformat(),
            },
            headers={"X-API-Key": api_key},
        )
        assert second.status_code == 202

    deadline = time.time() + 20
    result = None
    while time.time() < deadline:
        with postgres_conn.cursor() as cur:
            cur.execute(
                "SELECT decision, risk_score, reasons FROM transactions WHERE txn_id = %s::uuid",
                (ids[1],),
            )
            result = cur.fetchone()
        if result:
            break
        time.sleep(0.25)
    assert result is not None
    assert result[0] == "BLOCK"
    assert "R5_impossible_travel" in [reason["code"] for reason in (result[2] or [])]

    login(page, seeded_acme["email"], seeded_acme["password"])
    page.get_by_role("link", name="Transactions", exact=True).click()
    page.wait_for_url("**/app/transactions")
    page.get_by_label("Search").fill(ids[1])
    expect(page.get_by_text(ids[1][:8] + "…", exact=True)).to_be_visible(timeout=20_000)

    with postgres_conn.cursor() as cur:
        cur.execute("DELETE FROM transactions WHERE txn_id = ANY(%s::uuid[])", (ids,))
    postgres_conn.commit()


@pytest.mark.parametrize("route", ["/app", "/app/transactions", "/app/alerts", "/app/settings"])
def test_authenticated_api_tenant_detail_isolation(route, page, seeded_acme) -> None:
    login(page, seeded_acme["email"], seeded_acme["password"])
    page.goto(f"{FRONTEND_URL}{route}")
    expect(page).to_have_url(f"{FRONTEND_URL}{route}")

    with httpx.Client(timeout=10) as client:
        login_response = client.post(
            f"{API_URL}/v1/auth/login",
            json={"email": seeded_acme["email"], "password": seeded_acme["password"]},
            headers={"X-Requested-With": "TransactIQ"},
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]
        response = client.get(
            f"{API_URL}/v1/transactions/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 404
