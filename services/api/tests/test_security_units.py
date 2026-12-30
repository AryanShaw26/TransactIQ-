from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import jwt
import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from app.config import Settings, get_settings
from app.deps import current_user, require_finance_or_admin
from app.errors import AppError
from app.security import clear_refresh_cookie, csrf_guard, set_refresh_cookie
from app.services.auth_service import slugify
from app.services.passwords import check_policy, hash_password, verify_password
from app.services.ratelimit import SlidingWindowLimiter
from app.services.tokens import create_access_token, decode_access_token


def test_password_hashing_and_policy() -> None:
    settings = get_settings()
    hashed = hash_password("Correct-Horse-Battery-99", settings)
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "Correct-Horse-Battery-99", settings) is True
    assert verify_password(hashed, "Wrong-Password-1234", settings) is False
    assert verify_password(None, "Anything-1234", settings) is False

    assert check_policy("short", email="a@b.com", name="Asha", company="Acme") != []
    assert check_policy("password1234", email="a@b.com", name="Asha", company="Acme") != []
    assert check_policy("Tr@nsactIQ-Secure-9876", email="a@b.com", name="Asha", company="Acme") == []


def test_jwt_validation_rejects_bad_tokens() -> None:
    settings = get_settings()
    uid = str(uuid4())
    session_exp = datetime.now(UTC) + timedelta(hours=24)
    token, expires_in = create_access_token(
        user_id=uid,
        company_id="acme-corp",
        role="org_admin",
        session_expires_at=session_exp,
        settings=settings,
    )
    assert expires_in <= 900
    claims = decode_access_token(token, settings)
    assert claims["sub"] == uid

    # alg: none rejected
    none_tok = jwt.encode(claims, "", algorithm="none")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(none_tok, settings)

    # wrong secret rejected
    bad_sig = jwt.encode(claims, "wrong-secret-wrong-secret-wrong-secret", algorithm="HS256")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(bad_sig, settings)

    # wrong audience rejected
    bad_aud = jwt.encode(
        {**claims, "aud": "other"}, settings.jwt_secret.get_secret_value(), algorithm="HS256"
    )
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(bad_aud, settings)


def test_sliding_window_rate_limiter() -> None:
    rl = SlidingWindowLimiter()
    for _ in range(3):
        ok, retry = rl.hit("k1", 3, 60)
        assert ok is True
        assert retry == 0
    ok, retry = rl.hit("k1", 3, 60)
    assert ok is False
    assert retry >= 1


def test_slugify_and_production_config_guard() -> None:
    assert slugify("Acme Corp Pvt. Ltd.") == "acme-corp-pvt-ltd"
    assert len(slugify("A")) >= 3

    with pytest.raises(ValueError):
        Settings(
            environment="production",
            jwt_secret="change-me-generate-with-openssl-rand-hex-32",
            cookie_secure=True,
        )

    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret="x" * 40, cookie_secure=False)

    with pytest.raises(ValueError, match="COOKIE_SAMESITE"):
        Settings(
            environment="production",
            jwt_secret="x" * 40,
            cookie_secure=True,
            cookie_samesite="lax",
        )

    production = Settings(
        environment="production",
        jwt_secret="x" * 40,
        cookie_secure=True,
        cookie_samesite="none",
    )
    assert production.cookie_samesite == "none"


@pytest.mark.asyncio
async def test_database_role_overrides_access_token_role() -> None:
    settings = get_settings()
    user_id = uuid4()
    token, _ = create_access_token(
        user_id=str(user_id),
        company_id="acme-corp",
        role="org_admin",
        session_expires_at=datetime.now(UTC) + timedelta(hours=24),
        settings=settings,
    )
    user = SimpleNamespace(
        user_id=user_id,
        company_id="acme-corp",
        department_id=None,
        role="employee",
        name="Asha Rao",
        email="asha@example.com",
        email_verified=True,
        is_active=True,
        password_changed_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    company = SimpleNamespace(name="Acme")
    session = AsyncMock(spec=AsyncSession)
    session.get.side_effect = [user, company]
    query_result = Mock()
    query_result.scalar_one_or_none.return_value = None
    session.execute.return_value = query_result

    identity = await current_user(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
        session,
        settings,
    )

    assert identity.role == "employee"
    with pytest.raises(AppError) as denied:
        await require_finance_or_admin(user=identity)
    assert denied.value.status == 403


def test_refresh_cookie_flags_and_csrf_origin_guard() -> None:
    settings = get_settings()
    response = Response()
    expiry = datetime.now(UTC) + timedelta(hours=1)
    set_refresh_cookie(response, "opaque-refresh", expiry, settings)
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Path=/v1/auth" in cookie
    assert "Max-Age=" in cookie

    clear_response = Response()
    clear_refresh_cookie(clear_response, settings)
    assert "Max-Age=0" in clear_response.headers["set-cookie"]

    valid_request = SimpleNamespace(
        headers={"x-requested-with": "TransactIQ", "origin": settings.cors_origin_list[0]}
    )
    csrf_guard(valid_request, settings)

    with pytest.raises(AppError) as missing_header:
        csrf_guard(SimpleNamespace(headers={"origin": settings.cors_origin_list[0]}), settings)
    assert missing_header.value.status == 403

    with pytest.raises(AppError) as invalid_origin:
        csrf_guard(
            SimpleNamespace(headers={"x-requested-with": "TransactIQ", "origin": "https://evil.example"}),
            settings,
        )
    assert invalid_origin.value.status == 403
