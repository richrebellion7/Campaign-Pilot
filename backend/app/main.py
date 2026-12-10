"""
FastAPI application factory and startup/shutdown wiring.

Role in the system : Top-level ASGI application mounting all `/api` routers and middleware.
Read this after    : backend/app/config.py
Key functions      : create_app
Design notes       : Uses a factory function (`create_app`) so tests can build isolated app
                     instances without side effects at import time.
"""

from fastapi import FastAPI

from app.api.routes_health import router as health_router
from app.logging_setup import configure_logging


def create_app() -> FastAPI:
    """Construct and configure the CampaignPilot FastAPI application."""
    configure_logging()
    application = FastAPI(
        title="CampaignPilot API",
        version="0.1.0",
        description="Agentic AI analyst for digital-marketing agencies.",
    )
    application.include_router(health_router, prefix="/api")
    return application


app = create_app()
