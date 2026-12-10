"""
Health check endpoint reporting liveness, DB connectivity, and LLM provider status.

Role in the system : Readiness and diagnostics endpoint at `GET /api/health`.
Read this after    : backend/app/main.py
Key functions      : health_check
Design notes       : Uses injected DB session and active LLM provider factory so health checks
                     reflect runtime provider switches without requiring app restart.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.llm.provider_factory import create_llm_provider
from app.schemas.api_models import HealthResponse

router = APIRouter(tags=["health"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/health", response_model=HealthResponse)
async def health_check(session: SessionDep) -> HealthResponse:
    """Return service liveness plus database and active LLM provider reachability."""
    db_ok = True
    db_detail = "database reachable"
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_detail = f"database error: {exc}"

    provider = create_llm_provider()
    llm_ok, llm_detail = provider.check_health()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database=db_ok,
        database_detail=db_detail,
        llm_provider=provider.provider_name,
        llm_reachable=llm_ok,
        llm_detail=llm_detail,
    )
