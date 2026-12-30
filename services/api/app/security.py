from datetime import datetime

from fastapi import Depends, Request, Response

from app.config import Settings, get_settings
from app.errors import forbidden
from app.services.tokens import utcnow

REFRESH_COOKIE = "tiq_refresh"


def set_refresh_cookie(resp: Response, raw: str, session_expires_at: datetime, settings: Settings) -> None:
    remaining = max(0, int((session_expires_at - utcnow()).total_seconds()))
    resp.set_cookie(
        key=REFRESH_COOKIE,
        value=raw,
        max_age=remaining,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/v1/auth",
    )


def clear_refresh_cookie(resp: Response, settings: Settings) -> None:
    resp.delete_cookie(
        key=REFRESH_COOKIE,
        path="/v1/auth",
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )


def csrf_guard(request: Request, settings: Settings = Depends(get_settings)) -> None:
    if request.headers.get("x-requested-with") != "TransactIQ":
        raise forbidden("Missing required header.")
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origin_list:
        raise forbidden("Origin not allowed.")
