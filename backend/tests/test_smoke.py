"""
Smoke tests verifying M0/M8 app factory, settings loading, and health endpoint.

Role in the system : Baseline test suite ensuring FastAPI app and config wire cleanly.
Read this after    : backend/app/main.py
Key functions      : test_health_endpoint_returns_ok, test_settings_load_defaults
Design notes       : Uses the in-memory SQLite engine fixture for fast health checks.
"""

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok(db_engine: Engine) -> None:
    """Verify GET /api/health returns 200 OK with database reachability true."""
    factory = sessionmaker(
        bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    client = TestClient(create_app(session_factory=factory, start_scheduler=False))
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] is True


def test_settings_load_defaults() -> None:
    """Verify Settings initializes typed guardrail defaults without magic numbers."""
    settings = Settings()
    assert settings.agent_max_steps == 8
    assert settings.max_budget_change_pct == 30.0
    assert settings.sql_row_limit == 500
