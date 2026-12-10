"""
Smoke tests verifying M0 scaffolding, settings loading, and health endpoint.

Role in the system : Baseline test suite ensuring the FastAPI app and config wire cleanly.
Read this after    : backend/app/main.py
Key functions      : test_health_endpoint_returns_ok, test_settings_load_defaults
Design notes       : Runs without external Postgres or LLM dependencies.
"""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok() -> None:
    """Verify GET /api/health returns 200 OK with status payload."""
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_load_defaults() -> None:
    """Verify Settings initializes typed guardrail defaults without magic numbers."""
    settings = Settings()
    assert settings.agent_max_steps == 8
    assert settings.max_budget_change_pct == 30.0
    assert settings.sql_row_limit == 500
