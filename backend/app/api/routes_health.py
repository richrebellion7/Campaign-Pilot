"""
Health check endpoint reporting service liveness.

Role in the system : Entry point for Docker healthchecks and readiness probes under `/api/health`.
Read this after    : backend/app/main.py
Key functions      : health_check
Design notes       : Extended in M8 with live DB and LLM provider reachability checks.
"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Return basic service liveness status."""
    return {"status": "ok"}
