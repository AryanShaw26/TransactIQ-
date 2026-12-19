import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.errors import error_response, install_error_handlers
from app.logging import (
    bind_log_context,
    clear_log_context,
    configure_logging,
    is_valid_request_id,
    request_id_ctx,
)
from app.routers import alerts, analytics, auth, company, demo, health, platform, system, transactions

log = structlog.get_logger()
MAX_BODY_BYTES = 1_048_576  # 1 MB


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    yield


def install_middleware(app: FastAPI, settings: Settings) -> None:
    # Starlette executes the last-added middleware outermost.
    # Add inner middlewares first, then CORS, then security headers, then request-id/logging.

    @app.middleware("http")
    async def body_limit_middleware(request: Request, call_next) -> Response:
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_BODY_BYTES:
                    return error_response(413, "validation_error", "Request body too large.")
            except ValueError:
                pass
        return await call_next(request)

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/v1/auth/"):
            response.headers["Cache-Control"] = "no-store"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Requested-With"],
        expose_headers=["X-Data-Source", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_and_log_middleware(request: Request, call_next) -> Response:
        clear_log_context()
        incoming = request.headers.get("x-request-id")
        req_id = incoming if is_valid_request_id(incoming) else str(uuid4())
        token = request_id_ctx.set(req_id)
        bind_log_context(request_id=req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            log.exception(
                "http.unhandled_error", method=request.method, path=request.url.path, duration_ms=duration_ms
            )
            response = error_response(500, "internal_error", "An unexpected error occurred.")
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        log.info(
            "http.request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="TransactIQ API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    install_middleware(app, settings)
    install_error_handlers(app)
    app.include_router(health.router)
    for r in (
        auth.router,
        company.router,
        demo.router,
        platform.router,
        transactions.router,
        alerts.router,
        analytics.router,
        system.router,
    ):
        app.include_router(r, prefix="/v1")
    return app


app = create_app()
