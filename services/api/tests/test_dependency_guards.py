from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.data.live_provider import LiveProvider
from app.data.mock_provider import MockProvider
from app.deps import (
    CurrentUser,
    current_user,
    get_provider,
    require_active_org_user,
    require_finance_or_admin,
    require_org_admin,
    require_platform_owner,
    reset_mock_provider,
)
from app.errors import AppError
from app.services.tokens import create_access_token


def _identity(*, role: str = "org_admin", company_id: str | None = "acme-demo") -> CurrentUser:
    return CurrentUser(
        user_id=uuid4(),
        company_id=company_id,
        department_id=None,
        role=role,
        name="Asha Rao",
        email="asha@example.com",
        email_verified=True,
        company_name="Acme Demo" if company_id else None,
    )


async def test_data_provider_selection_and_mock_cache() -> None:
    reset_mock_provider()
    settings = get_settings()
    mock_provider = get_provider(settings)
    assert isinstance(mock_provider, MockProvider)
    assert get_provider(settings) is mock_provider

    live_settings = Settings(data_mode="live", jwt_secret="test-secret-test-secret-test-secret")
    assert isinstance(get_provider(live_settings), LiveProvider)


@pytest.mark.asyncio
async def test_current_user_rejects_missing_credentials_inactive_and_invalidated_sessions() -> None:
    session = AsyncMock(spec=AsyncSession)
    settings = get_settings()

    with pytest.raises(AppError) as missing:
        await current_user(None, session, settings)
    assert missing.value.status == 401

    user_id = uuid4()
    token, _ = create_access_token(
        user_id=str(user_id),
        company_id="acme-demo",
        role="org_admin",
        session_expires_at=datetime.now(UTC) + timedelta(hours=1),
        settings=settings,
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    session.get.return_value = SimpleNamespace(is_active=False)

    with pytest.raises(AppError) as inactive:
        await current_user(credentials, session, settings)
    assert inactive.value.status == 401

    session.get.return_value = SimpleNamespace(
        user_id=user_id,
        company_id="acme-demo",
        department_id=None,
        role="org_admin",
        name="Asha Rao",
        email="asha@example.com",
        email_verified=True,
        is_active=True,
        password_changed_at=datetime.now(UTC) + timedelta(minutes=1),
    )
    with pytest.raises(AppError) as invalidated:
        await current_user(credentials, session, settings)
    assert invalidated.value.status == 401


@pytest.mark.asyncio
async def test_role_guards_enforce_organization_and_platform_boundaries() -> None:
    with pytest.raises(AppError) as no_company:
        await require_active_org_user(user=_identity(role="platform_owner", company_id=None))
    assert no_company.value.status == 403

    with pytest.raises(AppError) as not_admin:
        await require_org_admin(user=_identity(role="finance_user"))
    assert not_admin.value.status == 403

    with pytest.raises(AppError) as not_finance:
        await require_finance_or_admin(user=_identity(role="employee"))
    assert not_finance.value.status == 403

    with pytest.raises(AppError) as not_platform:
        await require_platform_owner(user=_identity())
    assert not_platform.value.status == 403

    owner = _identity(role="platform_owner", company_id=None)
    assert await require_platform_owner(user=owner) is owner


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "license_status,expires_at",
    [
        ("revoked", datetime.now(UTC) + timedelta(days=1)),
        ("active", datetime.now(UTC) - timedelta(seconds=1)),
    ],
)
async def test_inactive_or_expired_company_license_blocks_organization(
    license_status: str, expires_at: datetime
) -> None:
    session = AsyncMock(spec=AsyncSession)
    result = Mock()
    result.scalar_one_or_none.return_value = SimpleNamespace(status=license_status, expires_at=expires_at)
    session.execute.return_value = result

    with pytest.raises(AppError) as denied:
        await require_active_org_user(user=_identity(), session=session)
    assert denied.value.status == 403
