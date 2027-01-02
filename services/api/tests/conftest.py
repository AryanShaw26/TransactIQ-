import os
import importlib.util
from datetime import UTC, datetime
from uuid import uuid4

import pytest

if importlib.util.find_spec("playwright") is None:
    collect_ignore = ["e2e"]

os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-test-secret"
os.environ["DATA_MODE"] = "mock"
os.environ["MOCK_ANCHOR"] = "2026-12-16T00:00:00Z"

from app.config import get_settings
from app.deps import CurrentUser, reset_mock_provider
from app.services.email_service import OUTBOX
from app.services.ratelimit import limiter


@pytest.fixture(autouse=True)
def _reset_state() -> None:
    limiter.reset()
    OUTBOX.clear()
    reset_mock_provider()
    get_settings.cache_clear()


@pytest.fixture
def demo_org_admin() -> CurrentUser:
    return CurrentUser(
        user_id=uuid4(),
        company_id="acme-corp",
        department_id=None,
        role="org_admin",
        name="Asha Rao",
        email="asha@acme.in",
        email_verified=True,
        company_name="Acme Corp",
    )


@pytest.fixture
def other_org_admin() -> CurrentUser:
    return CurrentUser(
        user_id=uuid4(),
        company_id="globex-corp",
        department_id=None,
        role="org_admin",
        name="Vikram Sen",
        email="vikram@globex.in",
        email_verified=True,
        company_name="Globex Corp",
    )


@pytest.fixture
def demo_platform_owner() -> CurrentUser:
    return CurrentUser(
        user_id=uuid4(),
        company_id=None,
        department_id=None,
        role="platform_owner",
        name="Platform Owner",
        email="owner@transactiq.local",
        email_verified=True,
        company_name=None,
    )


@pytest.fixture
def fixed_anchor() -> datetime:
    return datetime(2026, 12, 16, 0, 0, 0, tzinfo=UTC)
