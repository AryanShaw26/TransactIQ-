from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session, get_session_factory
from app.deps import CurrentUser, current_user
from app.errors import rate_limited
from app.models.company import Company
from app.models.user import User
from app.schemas.auth import (
    AcceptedResponse,
    AuthResponse,
    ChangePasswordRequest,
    CompanyBrief,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UpdateMeRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.schemas.common import ERROR_RESPONSES
from app.security import REFRESH_COOKIE, clear_refresh_cookie, csrf_guard, set_refresh_cookie
from app.services import auth_service
from app.services.ratelimit import client_ip, limiter, rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


def _check_limit(name: str, key: str, limit: int, window_s: int, *, fail_closed: bool = False) -> None:
    ok, retry_after = limiter.hit(f"{name}:{key}", limit, window_s, fail_closed=fail_closed)
    if not ok:
        raise rate_limited(retry_after)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new company and Organization Admin",
    responses=ERROR_RESPONSES,
    dependencies=[Depends(rate_limit("register_ip", 5, 3600, client_ip))],
)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    bg: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    auth_resp, raw_refresh, session_exp = await auth_service.register_user(
        session,
        name=body.name,
        email=str(body.email),
        company_name=body.company_name,
        password=body.password,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        settings=settings,
        bg=bg,
    )
    set_refresh_cookie(response, raw_refresh, session_exp, settings)
    return auth_resp


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in with email and password",
    responses=ERROR_RESPONSES,
)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    ip = client_ip(request)
    norm_email = str(body.email).strip().lower()
    _check_limit("login", f"{ip}:{norm_email}", 10, 900, fail_closed=True)

    auth_resp, raw_refresh, session_exp = await auth_service.login_user(
        session,
        email=norm_email,
        password=body.password,
        ip=ip,
        user_agent=request.headers.get("user-agent"),
        settings=settings,
    )
    set_refresh_cookie(response, raw_refresh, session_exp, settings)
    return auth_resp


@router.post(
    "/refresh",
    response_model=RefreshResponse,
    summary="Rotate refresh token and obtain a new access token",
    responses=ERROR_RESPONSES,
    dependencies=[Depends(csrf_guard)],
)
async def refresh(
    request: Request,
    response: Response,
    tiq_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RefreshResponse:
    try:
        ref_resp, new_raw, session_exp = await auth_service.rotate_refresh(
            session,
            raw_token=tiq_refresh,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
            settings=settings,
        )
    except Exception:
        clear_refresh_cookie(response, settings)
        raise
    set_refresh_cookie(response, new_raw, session_exp, settings)
    return ref_resp


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out and revoke current session family",
    responses=ERROR_RESPONSES,
    dependencies=[Depends(csrf_guard)],
)
async def logout(
    response: Response,
    tiq_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    await auth_service.logout_session(session, tiq_refresh)
    clear_refresh_cookie(response, settings)


@router.get(
    "/me",
    response_model=UserOut,
    summary="Get current authenticated user",
    responses=ERROR_RESPONSES,
)
async def get_me(user: CurrentUser = Depends(current_user)) -> UserOut:
    return UserOut(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        email_verified=user.email_verified,
        department_id=user.department_id,
        company=CompanyBrief(company_id=user.company_id, name=user.company_name or "")
        if user.company_id
        else None,
    )


@router.patch(
    "/me",
    response_model=UserOut,
    summary="Update current user profile name",
    responses=ERROR_RESPONSES,
)
async def update_me(
    body: UpdateMeRequest,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    db_user = await session.get(User, user.user_id)
    assert db_user is not None
    db_user.name = body.name
    await session.commit()
    comp = await session.get(Company, db_user.company_id) if db_user.company_id else None
    return UserOut(
        user_id=db_user.user_id,
        name=db_user.name,
        email=db_user.email,
        role=db_user.role,  # type: ignore[arg-type]
        email_verified=db_user.email_verified,
        department_id=db_user.department_id,
        company=CompanyBrief(company_id=comp.company_id, name=comp.name) if comp else None,
    )


@router.post(
    "/verify-email",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Verify email address using a one-time token",
    responses=ERROR_RESPONSES,
)
async def verify_email(
    body: VerifyEmailRequest,
    session: AsyncSession = Depends(get_session),
) -> None:
    await auth_service.verify_email_token(session, body.token)


@router.post(
    "/resend-verification",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Resend email verification link",
    responses=ERROR_RESPONSES,
)
async def resend_verification(
    bg: BackgroundTasks,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    _check_limit("resend_verify", str(user.user_id), 3, 3600)
    await auth_service.resend_verification_email(session, user_id=user.user_id, settings=settings, bg=bg)


@router.post(
    "/forgot-password",
    response_model=AcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset email",
    responses=ERROR_RESPONSES,
)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    bg: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> AcceptedResponse:
    ip = client_ip(request)
    norm_email = str(body.email).strip().lower()
    _check_limit("forgot_ip", ip, 5, 3600)
    _check_limit("forgot_email", norm_email, 5, 3600)
    bg.add_task(
        auth_service.request_password_reset_task,
        get_session_factory(),
        email=norm_email,
        settings=settings,
    )
    return AcceptedResponse()


@router.post(
    "/reset-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Reset password with a one-time token",
    responses=ERROR_RESPONSES,
)
async def reset_password(
    body: ResetPasswordRequest,
    bg: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    await auth_service.reset_password_with_token(
        session,
        raw_token=body.token,
        new_password=body.new_password,
        settings=settings,
        bg=bg,
    )


@router.post(
    "/change-password",
    response_model=RefreshResponse,
    summary="Change password for the current authenticated user",
    responses=ERROR_RESPONSES,
)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    bg: BackgroundTasks,
    tiq_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RefreshResponse:
    ref_resp, new_raw, session_exp = await auth_service.change_password(
        session,
        user_id=user.user_id,
        current_password=body.current_password,
        new_password=body.new_password,
        current_refresh_raw=tiq_refresh,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        settings=settings,
        bg=bg,
    )
    set_refresh_cookie(response, new_raw, session_exp, settings)
    return ref_resp
