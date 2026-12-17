import hashlib
import secrets
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import jwt

from app.config import Settings


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: str,
    company_id: str | None,
    role: str,
    session_expires_at: datetime,
    settings: Settings,
) -> tuple[str, int]:
    now = int(time.time())
    session_exp = int(session_expires_at.timestamp())
    exp = min(now + settings.jwt_access_minutes * 60, session_exp)
    expires_in = max(0, exp - now)
    payload: dict[str, Any] = {
        "sub": user_id,
        "company_id": company_id,
        "role": role,
        "iat": now,
        "exp": exp,
        "session_exp": session_exp,
        "jti": uuid4().hex,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "typ": "access",
    }
    token = jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    return token, expires_in


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    claims = jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "iss", "aud", "session_exp", "typ"]},
    )
    if claims.get("typ") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return claims
