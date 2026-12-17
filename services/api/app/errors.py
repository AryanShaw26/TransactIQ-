from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging import request_id_ctx


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details or []
        self.headers = headers or {}


def error_response(
    status: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": request_id_ctx.get(None),
            }
        },
    )


def unauthorized(
    message: str = "Authentication required.", details: list[dict[str, Any]] | None = None
) -> AppError:
    return AppError(401, "unauthorized", message, details=details)


def forbidden(
    message: str = "You do not have permission to perform this action.",
    details: list[dict[str, Any]] | None = None,
) -> AppError:
    return AppError(403, "forbidden", message, details=details)


def not_found(message: str = "Resource not found.") -> AppError:
    return AppError(404, "not_found", message)


def validation_error(
    message: str = "Validation failed.", details: list[dict[str, Any]] | None = None
) -> AppError:
    return AppError(422, "validation_error", message, details=details)


def rate_limited(retry_after: int) -> AppError:
    return AppError(
        429,
        "rate_limited",
        "Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])[1:])
                or str(err.get("loc", ["body"])[-1]),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return error_response(422, "validation_error", "Validation failed.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 401:
            return error_response(401, "unauthorized", str(exc.detail) or "Authentication required.")
        if exc.status_code == 403:
            return error_response(403, "forbidden", str(exc.detail) or "Forbidden.")
        if exc.status_code in (404, 405):
            return error_response(exc.status_code, "not_found", "Resource not found.")
        return error_response(exc.status_code, "unavailable", "Service unavailable.")

    @app.exception_handler(Exception)
    async def _unhandled_error(_: Request, __: Exception) -> JSONResponse:
        return error_response(500, "internal_error", "An unexpected error occurred.")
