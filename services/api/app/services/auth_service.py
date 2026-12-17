import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import structlog
from fastapi import BackgroundTasks
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import forbidden, unauthorized, validation_error
from app.models.auth_tokens import EmailToken, RefreshToken
from app.models.company import Company, CompanyLicense, CompanySettings
from app.models.user import User
from app.schemas.auth import AuthResponse, CompanyBrief, RefreshResponse, UserOut
from app.services.email_service import send_templated_email
from app.services.passwords import check_needs_rehash, check_policy, hash_password, verify_password
from app.services.tokens import create_access_token, new_opaque_token, sha256_hex, utcnow

log = structlog.get_logger()
GRACE_WINDOW = timedelta(seconds=10)
MAX_FAILED_LOGINS = 10
LOCKOUT_DURATION = timedelta(minutes=15)


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    base = (base or "company")[:35].strip("-")
    if len(base) < 3:
        base = f"{base}-co"[:40].strip("-")
    return base


def _user_out(user: User, company: Company | None) -> UserOut:
    return UserOut(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        email_verified=user.email_verified,
        department_id=user.department_id,
        company=CompanyBrief(company_id=company.company_id, name=company.name) if company else None,
    )


async def _issue_email_token(
    session: AsyncSession,
    *,
    user: User,
    purpose: str,
    expires_delta: timedelta,
) -> str:
    now = utcnow()
    await session.execute(
        update(EmailToken)
        .where(
            EmailToken.user_id == user.user_id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None)
        )
        .values(used_at=now)
    )
    raw = new_opaque_token()
    session.add(
        EmailToken(
            user_id=user.user_id,
            company_id=user.company_id,
            purpose=purpose,
            token_hash=sha256_hex(raw),
            expires_at=now + expires_delta,
        )
    )
    return raw


async def revoke_family(session: AsyncSession, family_id: UUID, now: datetime) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_all_user_tokens(
    session: AsyncSession, user_id: UUID, now: datetime, exclude_family: UUID | None = None
) -> None:
    stmt = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
    if exclude_family is not None:
        stmt = stmt.where(RefreshToken.family_id != exclude_family)
    await session.execute(stmt.values(revoked_at=now))


async def register_user(
    session: AsyncSession,
    *,
    name: str,
    email: str,
    company_name: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
    bg: BackgroundTasks,
) -> tuple[AuthResponse, str, datetime]:
    norm_email = email.strip().lower()
    policy_errs = check_policy(password, email=norm_email, name=name, company=company_name)
    if policy_errs:
        raise validation_error(
            "Password does not meet requirements.", [{"field": "password", "message": m} for m in policy_errs]
        )

    pw_hash = hash_password(password, settings)
    base_slug = slugify(company_name)
    now = utcnow()
    session_exp = now + timedelta(hours=settings.session_max_hours)

    company: Company | None = None
    user: User | None = None
    raw_refresh = new_opaque_token()
    raw_verify = ""

    for attempt in range(5):
        candidate_slug = base_slug if attempt == 0 else f"{base_slug[:35]}-{secrets.token_hex(2)}"
        try:
            async with session.begin_nested():
                company = Company(company_id=candidate_slug, name=company_name)
                session.add(company)
                await session.flush()

                session.add(CompanySettings(company_id=company.company_id))
                session.add(
                    CompanyLicense(company_id=company.company_id, plan_name="v1_foundation", status="active")
                )

                user = User(
                    company_id=company.company_id,
                    email=norm_email,
                    password_hash=pw_hash,
                    name=name,
                    role="org_admin",
                    email_verified=False,
                    last_login_at=now,
                    password_changed_at=now,
                )
                session.add(user)
                await session.flush()

                session.add(
                    RefreshToken(
                        user_id=user.user_id,
                        company_id=company.company_id,
                        family_id=uuid4(),
                        token_hash=sha256_hex(raw_refresh),
                        expires_at=session_exp,
                        session_expires_at=session_exp,
                        user_agent=user_agent,
                        ip=ip,
                    )
                )
                raw_verify = await _issue_email_token(
                    session,
                    user=user,
                    purpose="verify_email",
                    expires_delta=timedelta(hours=settings.verify_token_hours),
                )
                await session.flush()
            break
        except IntegrityError as exc:
            err_msg = str(exc.orig).lower()
            if "uq_users_email" in err_msg or "users_email" in err_msg or "email" in err_msg:
                raise validation_error(
                    "Unable to register with this email.",
                    [{"field": "email", "message": "This email cannot be used to register."}],
                ) from exc
            if attempt == 4:
                raise validation_error(
                    "Could not allocate company identifier.",
                    [{"field": "company_name", "message": "Try a different company name."}],
                ) from exc

    await session.commit()
    assert user is not None and company is not None

    verify_link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={raw_verify}"
    bg.add_task(
        send_templated_email,
        to=user.email,
        subject="Verify your TransactIQ email",
        template_prefix="verify_email",
        context={"name": user.name, "link": verify_link, "hours": settings.verify_token_hours},
        settings=settings,
    )

    access_token, expires_in = create_access_token(
        user_id=str(user.user_id),
        company_id=user.company_id,
        role=user.role,
        session_expires_at=session_exp,
        settings=settings,
    )
    log.info("auth.register", user_id=str(user.user_id), company_id=company.company_id)
    return (
        AuthResponse(access_token=access_token, expires_in=expires_in, user=_user_out(user, company)),
        raw_refresh,
        session_exp,
    )


async def login_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
) -> tuple[AuthResponse, str, datetime]:
    norm_email = email.strip().lower()
    user = (await session.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()
    now = utcnow()

    valid = verify_password(user.password_hash if user else None, password, settings)
    if user is None or not user.is_active:
        log.info("auth.login.failure", reason="unknown_or_inactive")
        raise unauthorized("Invalid email or password.")

    if user.locked_until and user.locked_until > now:
        log.info("auth.login.failure", user_id=str(user.user_id), reason="locked")
        raise unauthorized("Invalid email or password.")

    if not valid:
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = now + LOCKOUT_DURATION
            log.warning("auth.login.locked", user_id=str(user.user_id))
        else:
            log.info("auth.login.failure", user_id=str(user.user_id), reason="bad_password")
        await session.commit()
        raise unauthorized("Invalid email or password.")

    if settings.require_email_verification and not user.email_verified:
        raise forbidden(
            "Please verify your email before logging in.", details=[{"reason": "email_not_verified"}]
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if check_needs_rehash(user.password_hash, settings):
        user.password_hash = hash_password(password, settings)

    session_exp = now + timedelta(hours=settings.session_max_hours)
    raw_refresh = new_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.user_id,
            company_id=user.company_id,
            family_id=uuid4(),
            token_hash=sha256_hex(raw_refresh),
            expires_at=session_exp,
            session_expires_at=session_exp,
            user_agent=user_agent,
            ip=ip,
        )
    )
    await session.commit()

    company = await session.get(Company, user.company_id) if user.company_id else None
    access_token, expires_in = create_access_token(
        user_id=str(user.user_id),
        company_id=user.company_id,
        role=user.role,
        session_expires_at=session_exp,
        settings=settings,
    )
    log.info("auth.login.success", user_id=str(user.user_id), company_id=user.company_id)
    return (
        AuthResponse(access_token=access_token, expires_in=expires_in, user=_user_out(user, company)),
        raw_refresh,
        session_exp,
    )


async def rotate_refresh(
    session: AsyncSession,
    *,
    raw_token: str | None,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
) -> tuple[RefreshResponse, str, datetime]:
    if not raw_token:
        raise unauthorized("Missing refresh token.")
    now = utcnow()
    row = (
        await session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_token)).with_for_update()
        )
    ).scalar_one_or_none()

    if row is None or row.revoked_at is not None or row.expires_at <= now or row.session_expires_at <= now:
        raise unauthorized("Session expired or invalid.")

    if row.rotated_at is not None:
        if now - row.rotated_at <= GRACE_WINDOW:
            raise unauthorized("Token already rotated.")
        await revoke_family(session, row.family_id, now)
        await session.commit()
        log.warning("auth.refresh.reuse_detected", family_id=str(row.family_id), user_id=str(row.user_id))
        raise unauthorized("Session revoked.")

    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise unauthorized("Session invalid.")

    new_raw = new_opaque_token()
    new_row = RefreshToken(
        user_id=user.user_id,
        company_id=user.company_id,
        family_id=row.family_id,
        token_hash=sha256_hex(new_raw),
        expires_at=row.session_expires_at,
        session_expires_at=row.session_expires_at,
        user_agent=user_agent,
        ip=ip,
    )
    session.add(new_row)
    await session.flush()
    row.rotated_at = now
    row.replaced_by = new_row.token_id
    await session.commit()

    access_token, expires_in = create_access_token(
        user_id=str(user.user_id),
        company_id=user.company_id,
        role=user.role,
        session_expires_at=row.session_expires_at,
        settings=settings,
    )
    return RefreshResponse(access_token=access_token, expires_in=expires_in), new_raw, row.session_expires_at


async def logout_session(session: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    row = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_token)))
    ).scalar_one_or_none()
    if row is not None:
        await revoke_family(session, row.family_id, utcnow())
        await session.commit()
        log.info("auth.logout", user_id=str(row.user_id), company_id=row.company_id)


async def verify_email_token(session: AsyncSession, raw_token: str) -> None:
    now = utcnow()
    row = (
        await session.execute(
            select(EmailToken)
            .where(EmailToken.token_hash == sha256_hex(raw_token), EmailToken.purpose == "verify_email")
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise validation_error("This link is invalid or has expired.")

    user = await session.get(User, row.user_id)
    if user is None:
        raise validation_error("This link is invalid or has expired.")

    row.used_at = now
    user.email_verified = True
    user.email_verified_at = now
    await session.commit()


async def resend_verification_email(
    session: AsyncSession,
    *,
    user_id: UUID,
    settings: Settings,
    bg: BackgroundTasks,
) -> None:
    user = await session.get(User, user_id)
    if user is None or user.email_verified:
        return
    raw = await _issue_email_token(
        session,
        user=user,
        purpose="verify_email",
        expires_delta=timedelta(hours=settings.verify_token_hours),
    )
    await session.commit()
    link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={raw}"
    bg.add_task(
        send_templated_email,
        to=user.email,
        subject="Verify your TransactIQ email",
        template_prefix="verify_email",
        context={"name": user.name, "link": link, "hours": settings.verify_token_hours},
        settings=settings,
    )


async def request_password_reset_task(
    session_factory,
    *,
    email: str,
    settings: Settings,
) -> None:
    norm_email = email.strip().lower()
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()
        if user is None or not user.is_active:
            return
        raw = await _issue_email_token(
            session,
            user=user,
            purpose="reset_password",
            expires_delta=timedelta(minutes=settings.reset_token_minutes),
        )
        await session.commit()
        log.info("auth.password.reset_requested", user_id=str(user.user_id), company_id=user.company_id)
        link = f"{settings.app_base_url.rstrip('/')}/reset-password?token={raw}"
        await send_templated_email(
            to=user.email,
            subject="Reset your TransactIQ password",
            template_prefix="reset_password",
            context={"name": user.name, "link": link, "minutes": settings.reset_token_minutes},
            settings=settings,
        )


async def reset_password_with_token(
    session: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
    settings: Settings,
    bg: BackgroundTasks,
) -> None:
    now = utcnow()
    row = (
        await session.execute(
            select(EmailToken)
            .where(EmailToken.token_hash == sha256_hex(raw_token), EmailToken.purpose == "reset_password")
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise validation_error("This link is invalid or has expired.")

    user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        raise validation_error("This link is invalid or has expired.")

    company = await session.get(Company, user.company_id) if user.company_id else None
    policy_errs = check_policy(
        new_password, email=user.email, name=user.name, company=company.name if company else ""
    )
    if policy_errs:
        raise validation_error(
            "Password does not meet requirements.",
            [{"field": "new_password", "message": m} for m in policy_errs],
        )

    row.used_at = now
    user.password_hash = hash_password(new_password, settings)
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    await revoke_all_user_tokens(session, user.user_id, now)
    await session.commit()

    log.info("auth.password.reset_completed", user_id=str(user.user_id), company_id=user.company_id)
    reset_link = f"{settings.app_base_url.rstrip('/')}/forgot-password"
    bg.add_task(
        send_templated_email,
        to=user.email,
        subject="Your TransactIQ password was changed",
        template_prefix="password_changed",
        context={"name": user.name, "reset_link": reset_link},
        settings=settings,
    )


async def change_password(
    session: AsyncSession,
    *,
    user_id: UUID,
    current_password: str,
    new_password: str,
    current_refresh_raw: str | None,
    ip: str | None,
    user_agent: str | None,
    settings: Settings,
    bg: BackgroundTasks,
) -> tuple[RefreshResponse, str, datetime]:
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized()

    if not verify_password(user.password_hash, current_password, settings):
        raise validation_error(
            "Current password is incorrect.",
            [{"field": "current_password", "message": "Current password is incorrect."}],
        )

    if current_password == new_password:
        raise validation_error(
            "New password must differ from current password.",
            [{"field": "new_password", "message": "Choose a different password."}],
        )

    company = await session.get(Company, user.company_id) if user.company_id else None
    policy_errs = check_policy(
        new_password, email=user.email, name=user.name, company=company.name if company else ""
    )
    if policy_errs:
        raise validation_error(
            "Password does not meet requirements.",
            [{"field": "new_password", "message": m} for m in policy_errs],
        )

    now = utcnow()
    user.password_hash = hash_password(new_password, settings)
    user.password_changed_at = now

    current_family: UUID | None = None
    session_exp = now + timedelta(hours=settings.session_max_hours)
    if current_refresh_raw:
        cur = (
            await session.execute(
                select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(current_refresh_raw))
            )
        ).scalar_one_or_none()
        if (
            cur is not None
            and cur.user_id == user.user_id
            and cur.revoked_at is None
            and cur.session_expires_at > now
        ):
            current_family = cur.family_id
            session_exp = cur.session_expires_at

    await revoke_all_user_tokens(session, user.user_id, now, exclude_family=current_family)

    new_raw = new_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.user_id,
            company_id=user.company_id,
            family_id=current_family or uuid4(),
            token_hash=sha256_hex(new_raw),
            expires_at=session_exp,
            session_expires_at=session_exp,
            user_agent=user_agent,
            ip=ip,
        )
    )
    await session.commit()

    access_token, expires_in = create_access_token(
        user_id=str(user.user_id),
        company_id=user.company_id,
        role=user.role,
        session_expires_at=session_exp,
        settings=settings,
    )
    log.info("auth.password.changed", user_id=str(user.user_id), company_id=user.company_id)
    reset_link = f"{settings.app_base_url.rstrip('/')}/forgot-password"
    bg.add_task(
        send_templated_email,
        to=user.email,
        subject="Your TransactIQ password was changed",
        template_prefix="password_changed",
        context={"name": user.name, "reset_link": reset_link},
        settings=settings,
    )
    return RefreshResponse(access_token=access_token, expires_in=expires_in), new_raw, session_exp
