"""
FastAPI application factory, middleware, error handlers, and scheduler lifespan wiring.

Role in the system : Top-level ASGI application mounting all `/api` routers and security checks.
Read this after    : backend/app/config.py, backend/app/api/routes_chat.py
Key functions      : create_app
Design notes       : Enforces optional API-key authentication, payload size limits, standard
                     `{ "error": { "code", "message" } }` JSON errors, and APScheduler lifecycle.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes_actions import router as actions_router
from app.api.routes_campaigns import router as campaigns_router
from app.api.routes_chat import router as chat_router
from app.api.routes_data_upload import router as upload_router
from app.api.routes_health import router as health_router
from app.api.routes_reports import router as reports_router
from app.api.routes_runs import router as runs_router
from app.api.routes_settings import router as settings_router
from app.config import Settings, get_settings
from app.db.session import get_session
from app.logging_setup import configure_logging
from app.mcp_client.mcp_tool_loader import get_mcp_server_pool
from app.services.weekly_report_scheduler import create_weekly_scheduler

EXEMPT_AUTH_PATHS: frozenset[str] = frozenset({"/api/health", "/docs", "/openapi.json", "/redoc"})


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def create_app(
    session_factory: sessionmaker[Session] | None = None,
    start_scheduler: bool = True,
    settings: Settings | None = None,
) -> FastAPI:
    """Construct and configure the CampaignPilot FastAPI application."""
    configure_logging()
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        scheduler = create_weekly_scheduler(cfg) if start_scheduler else None
        if scheduler is not None:
            scheduler.start()
        pool = get_mcp_server_pool()
        warmup_task: asyncio.Task[None] | None = None
        if start_scheduler:
            pool.enable()
            if not cfg.lazy_mcp_warmup:
                warmup_task = asyncio.create_task(pool.warm_up(), name="mcp-pool-warmup")
        try:
            yield
        finally:
            if warmup_task is not None and not warmup_task.done():
                warmup_task.cancel()
                await asyncio.gather(warmup_task, return_exceptions=True)
            await pool.close_all()
            if scheduler is not None:
                scheduler.shutdown(wait=False)

    application = FastAPI(
        title="CampaignPilot API",
        version="0.1.0",
        description="Agentic AI analyst for digital-marketing agencies.",
        lifespan=lifespan,
    )

    cors_list = [origin.strip() for origin in cfg.cors_origins.split(",") if origin.strip()]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_list,
        allow_origin_regex=cfg.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def enforce_limits_and_api_key(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > cfg.max_request_bytes:
                    return _error_response(
                        413,
                        "payload_too_large",
                        f"Request exceeds max size of {cfg.max_request_bytes} bytes.",
                    )
            except ValueError:
                pass

        if (
            cfg.api_key
            and request.method != "OPTIONS"
            and request.url.path.startswith("/api")
            and request.url.path not in EXEMPT_AUTH_PATHS
        ):
            provided = request.headers.get("x-api-key", "")
            if provided != cfg.api_key:
                return _error_response(401, "unauthorized", "Invalid or missing X-API-Key.")

        return await call_next(request)

    @application.exception_handler(HTTPException)
    async def http_exception_handler(_req: Request, exc: HTTPException) -> JSONResponse:
        return _error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _req: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(422, "validation_error", str(exc.errors()))

    if session_factory is not None:

        def _override_session() -> Generator[Session, None, None]:
            db = session_factory()
            try:
                yield db
            finally:
                db.close()

        application.dependency_overrides[get_session] = _override_session

    for router in (
        health_router,
        campaigns_router,
        chat_router,
        runs_router,
        actions_router,
        reports_router,
        upload_router,
        settings_router,
    ):
        application.include_router(router, prefix="/api")

    return application


app = create_app(start_scheduler=True)
