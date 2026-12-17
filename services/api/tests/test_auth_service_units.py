from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import AppError
from app.services import auth_service
from app.services.tokens import decode_access_token, sha256_hex


def _session_with_result(result_value):
    session = AsyncMock(spec=AsyncSession)
    result = Mock()
    result.scalar_one_or_none.return_value = result_value
    session.execute.return_value = result
    return session


def _user(**overrides):
    values = {
        "user_id": uuid4(),
        "company_id": "acme-demo",
        "department_id": None,
        "email": "asha@example.com",
        "password_hash": "argon2-hash",
        "name": "Asha Rao",
        "role": "org_admin",
        "email_verified": True,
        "email_verified_at": None,
        "is_active": True,
        "failed_login_count": 0,
        "locked_until": None,
        "last_login_at": None,
    }
    return SimpleNamespace(**(values | overrides))


@pytest.mark.asyncio
async def test_login_normalizes_email_and_creates_fixed_lifetime_session() -> None:
    user = _user(failed_login_count=3)
    company = SimpleNamespace(company_id="acme-demo", name="Acme Demo")
    session = _session_with_result(user)
    session.get.return_value = company

    with (
        patch.object(auth_service, "verify_password", return_value=True),
        patch.object(auth_service, "check_needs_rehash", return_value=False),
    ):
        response, raw_refresh, session_exp = await auth_service.login_user(
            session,
            email="  ASHA@EXAMPLE.COM ",
            password="Correct-Horse-Battery-99",
            ip="127.0.0.1",
            user_agent="unit-test",
            settings=get_settings(),
        )

    persisted_token = session.add.call_args.args[0]
    assert response.user.email == "asha@example.com"
    assert response.user.company.name == "Acme Demo"
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert persisted_token.token_hash == sha256_hex(raw_refresh)
    assert persisted_token.expires_at == session_exp
    assert persisted_token.session_expires_at == session_exp
    assert session_exp - user.last_login_at == timedelta(hours=get_settings().session_max_hours)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_register_creates_tenant_admin_tokens_and_verification_email() -> None:
    class NestedTransaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

    session = _session_with_result(None)
    session.begin_nested = Mock(return_value=NestedTransaction())

    async def flush_added_users():
        for call in session.add.call_args_list:
            row = call.args[0]
            if row.__class__.__name__ == "User" and row.user_id is None:
                row.user_id = uuid4()

    session.flush.side_effect = flush_added_users
    settings = get_settings()
    background_tasks = BackgroundTasks()

    with (
        patch.object(auth_service, "check_policy", return_value=[]),
        patch.object(auth_service, "hash_password", return_value="argon2-hash"),
    ):
        response, raw_refresh, session_exp = await auth_service.register_user(
            session,
            name="Asha Rao",
            email=" ASHA@EXAMPLE.COM ",
            company_name="Acme Demo",
            password="Correct-Horse-Battery-99",
            ip="127.0.0.1",
            user_agent="unit-test",
            settings=settings,
            bg=background_tasks,
        )

    added = [call.args[0] for call in session.add.call_args_list]
    company = next(row for row in added if row.__class__.__name__ == "Company")
    admin = next(row for row in added if row.__class__.__name__ == "User")
    license_row = next(row for row in added if row.__class__.__name__ == "CompanyLicense")
    refresh_row = next(row for row in added if row.__class__.__name__ == "RefreshToken")

    assert company.company_id == "acme-demo"
    assert admin.email == "asha@example.com"
    assert admin.role == "org_admin"
    assert license_row.status == "active"
    assert refresh_row.token_hash == sha256_hex(raw_refresh)
    assert refresh_row.session_expires_at == session_exp
    assert response.user.user_id == admin.user_id
    assert len(background_tasks.tasks) == 1
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_login_failures_are_generic_and_lock_after_ten_attempts() -> None:
    user = _user()
    session = _session_with_result(None)
    session.execute.return_value.scalar_one_or_none.side_effect = [None, user] + [user] * 11

    with patch.object(auth_service, "verify_password", return_value=False):
        failures = []
        for password in ("wrong", "wrong"):
            with pytest.raises(AppError) as exc:
                await auth_service.login_user(
                    session,
                    email="asha@example.com",
                    password=password,
                    ip=None,
                    user_agent=None,
                    settings=get_settings(),
                )
            failures.append((exc.value.status, exc.value.code, exc.value.message))

        assert failures[0] == failures[1] == (401, "unauthorized", "Invalid email or password.")

        for _ in range(10):
            with pytest.raises(AppError) as exc:
                await auth_service.login_user(
                    session,
                    email=user.email,
                    password="wrong",
                    ip=None,
                    user_agent=None,
                    settings=get_settings(),
                )
            assert exc.value.status == 401

    assert user.failed_login_count == auth_service.MAX_FAILED_LOGINS
    assert user.locked_until is not None
    assert user.locked_until > datetime.now(UTC)


@pytest.mark.asyncio
async def test_refresh_reuse_revokes_family_but_parallel_grace_does_not() -> None:
    now = datetime.now(UTC)
    row = SimpleNamespace(
        user_id=uuid4(),
        family_id=uuid4(),
        company_id="acme-demo",
        revoked_at=None,
        expires_at=now + timedelta(hours=1),
        session_expires_at=now + timedelta(hours=1),
        rotated_at=now - timedelta(seconds=11),
    )
    session = _session_with_result(row)

    with pytest.raises(AppError) as reused:
        await auth_service.rotate_refresh(
            session,
            raw_token="old-refresh",
            ip=None,
            user_agent=None,
            settings=get_settings(),
        )

    assert reused.value.status == 401
    assert session.execute.await_count == 2
    session.commit.assert_awaited_once()

    row.rotated_at = datetime.now(UTC) - timedelta(seconds=1)
    session.execute.reset_mock()
    session.commit.reset_mock()

    with pytest.raises(AppError) as parallel:
        await auth_service.rotate_refresh(
            session,
            raw_token="old-refresh",
            ip=None,
            user_agent=None,
            settings=get_settings(),
        )

    assert parallel.value.status == 401
    session.execute.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_refresh_rotation_preserves_session_deadline_and_family() -> None:
    now = datetime.now(UTC)
    user = _user()
    row = SimpleNamespace(
        user_id=user.user_id,
        family_id=uuid4(),
        company_id=user.company_id,
        token_id=uuid4(),
        revoked_at=None,
        expires_at=now + timedelta(hours=5),
        session_expires_at=now + timedelta(hours=5),
        rotated_at=None,
        replaced_by=None,
    )
    session = _session_with_result(row)
    session.get.return_value = user

    response, new_raw, session_exp = await auth_service.rotate_refresh(
        session,
        raw_token="old-refresh",
        ip="127.0.0.1",
        user_agent="unit-test",
        settings=get_settings(),
    )

    new_row = session.add.call_args.args[0]
    claims = decode_access_token(response.access_token, get_settings())
    assert new_raw
    assert row.rotated_at is not None
    assert new_row.family_id == row.family_id
    assert new_row.expires_at == row.session_expires_at
    assert new_row.session_expires_at == row.session_expires_at
    assert session_exp == row.session_expires_at
    assert claims["session_exp"] == int(session_exp.timestamp())
    session.flush.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_verification_token_is_single_use() -> None:
    user = _user()
    row = SimpleNamespace(
        user_id=user.user_id, used_at=None, expires_at=datetime.now(UTC) + timedelta(hours=1)
    )
    session = _session_with_result(row)
    session.get.return_value = user

    await auth_service.verify_email_token(session, "one-time-token")
    assert user.email_verified is True
    assert user.email_verified_at is not None
    session.commit.assert_awaited_once()

    with pytest.raises(AppError) as repeated:
        await auth_service.verify_email_token(session, "one-time-token")
    assert repeated.value.status == 422
    assert session.commit.await_count == 1


@pytest.mark.asyncio
async def test_logout_revokes_the_refresh_family() -> None:
    row = SimpleNamespace(user_id=uuid4(), family_id=uuid4(), company_id="acme-demo")
    session = _session_with_result(row)

    await auth_service.logout_session(session, "refresh-token")

    assert session.execute.await_count == 2
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_resend_verification_issues_a_fresh_email_token() -> None:
    user = _user(email_verified=False)
    session = _session_with_result(None)
    session.get.return_value = user
    background_tasks = BackgroundTasks()

    await auth_service.resend_verification_email(
        session,
        user_id=user.user_id,
        settings=get_settings(),
        bg=background_tasks,
    )

    assert any(
        row.__class__.__name__ == "EmailToken"
        for row in (call.args[0] for call in session.add.call_args_list)
    )
    assert len(background_tasks.tasks) == 1
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_change_password_rotates_current_session_and_revokes_others() -> None:
    user = _user()
    company = SimpleNamespace(name="Acme Demo")
    session = _session_with_result(None)
    session.get.side_effect = [user, company]
    background_tasks = BackgroundTasks()

    with (
        patch.object(auth_service, "verify_password", return_value=True),
        patch.object(auth_service, "check_policy", return_value=[]),
        patch.object(auth_service, "hash_password", return_value="new-argon2-hash"),
    ):
        response, raw_refresh, session_exp = await auth_service.change_password(
            session,
            user_id=user.user_id,
            current_password="Old-Unique-Password-987",
            new_password="New-Unique-Password-987",
            current_refresh_raw=None,
            ip="127.0.0.1",
            user_agent="unit-test",
            settings=get_settings(),
            bg=background_tasks,
        )

    refresh_row = session.add.call_args.args[0]
    assert user.password_hash == "new-argon2-hash"
    assert refresh_row.token_hash == sha256_hex(raw_refresh)
    assert refresh_row.expires_at == session_exp
    assert session.execute.await_count == 1
    assert response.access_token
    assert len(background_tasks.tasks) == 1
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_password_reset_revokes_all_refresh_tokens_and_consumes_token() -> None:
    user = _user(failed_login_count=8, locked_until=datetime.now(UTC) + timedelta(minutes=5))
    company = SimpleNamespace(name="Acme")
    row = SimpleNamespace(
        user_id=user.user_id, used_at=None, expires_at=datetime.now(UTC) + timedelta(minutes=30)
    )
    session = _session_with_result(row)
    session.get.return_value = user
    session.get.side_effect = [user, company]
    background_tasks = BackgroundTasks()

    with (
        patch.object(auth_service, "check_policy", return_value=[]),
        patch.object(auth_service, "hash_password", return_value="new-argon2-hash"),
    ):
        await auth_service.reset_password_with_token(
            session,
            raw_token="reset-token",
            new_password="New-Unique-Password-987",
            settings=get_settings(),
            bg=background_tasks,
        )

    assert row.used_at is not None
    assert user.password_hash == "new-argon2-hash"
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert session.execute.await_count == 2
    session.commit.assert_awaited_once()
    assert len(background_tasks.tasks) == 1
