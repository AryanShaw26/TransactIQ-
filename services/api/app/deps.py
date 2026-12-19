import time
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.data.live_provider import LiveProvider
from app.data.mock_provider import MockProvider
from app.data.provider import DataProvider
from app.db import get_session
from app.errors import forbidden, unauthorized
from app.logging import bind_log_context
from app.models.company import Company, CompanyLicense
from app.models.user import User
from app.services.tokens import decode_access_token, utcnow

bearer = HTTPBearer(auto_error=False)

_mock_provider: MockProvider | None = None
_live_provider: LiveProvider | None = None
_redis_client = None


def get_redis(settings: Settings = Depends(get_settings)):
    global _redis_client
    if _redis_client is None:
        import redis

        _redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
    return _redis_client


def get_provider(settings: Settings = Depends(get_settings)) -> DataProvider:
    global _mock_provider, _live_provider
    if settings.data_mode == "live":
        if _live_provider is None:
            _live_provider = LiveProvider()
        return _live_provider
    if _mock_provider is None:
        _mock_provider = MockProvider(settings)
    return _mock_provider


def reset_mock_provider() -> None:
    global _mock_provider
    _mock_provider = None


@dataclass
class CurrentUser:
    user_id: UUID
    company_id: str | None
    department_id: UUID | None
    role: str
    name: str
    email: str
    email_verified: bool
    company_name: str | None = None


async def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if creds is None:
        raise unauthorized()
    try:
        claims = decode_access_token(creds.credentials, settings)
        user_uuid = UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthorized() from exc

    now_ts = int(time.time())
    if now_ts >= int(claims["session_exp"]):
        raise unauthorized("Session expired.")

    user = await session.get(User, user_uuid)
    if user is None or not user.is_active:
        raise unauthorized()

    if int(claims["iat"]) < int(user.password_changed_at.timestamp()):
        raise unauthorized("Session invalidated by password change.")

    company_name: str | None = None
    if user.company_id is not None:
        comp = await session.get(Company, user.company_id)
        company_name = comp.name if comp else None

    bind_log_context(user_id=str(user.user_id), company_id=user.company_id)
    return CurrentUser(
        user_id=user.user_id,
        company_id=user.company_id,
        department_id=user.department_id,
        role=user.role,
        name=user.name,
        email=user.email,
        email_verified=user.email_verified,
        company_name=company_name,
    )


async def require_active_org_user(
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> CurrentUser:
    if user.role == "platform_owner" or user.company_id is None:
        raise forbidden("Organisation membership required.")
    lic = (
        await session.execute(
            select(CompanyLicense)
            .where(CompanyLicense.company_id == user.company_id)
            .order_by(CompanyLicense.issued_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if lic is not None:
        now = utcnow()
        if lic.status != "active" or (lic.expires_at is not None and lic.expires_at <= now):
            raise forbidden(
                "Your organisation's licence is not active.",
                details=[{"reason": "license_inactive", "status": lic.status}],
            )
    return user


async def require_org_admin(user: CurrentUser = Depends(require_active_org_user)) -> CurrentUser:
    if user.role != "org_admin":
        raise forbidden("Organization Admin access required.")
    return user


async def require_finance_or_admin(user: CurrentUser = Depends(require_active_org_user)) -> CurrentUser:
    if user.role not in ("org_admin", "finance_user"):
        raise forbidden("Finance or Organization Admin access required.")
    return user


async def require_platform_owner(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    if user.role != "platform_owner" or user.company_id is not None:
        raise forbidden("Platform Owner access required.")
    return user


def set_data_source_header(response: Response, provider: DataProvider) -> None:
    response.headers["X-Data-Source"] = provider.source
