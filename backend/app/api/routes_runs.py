"""
API routes for inspecting recorded agent runs and tool traces.

Role in the system : Exposes `GET /api/runs` and `GET /api/runs/{id}` for debugging & UI.
Read this after    : backend/app/services/run_recorder.py
Key functions      : get_runs, get_run_detail
Design notes       : Returns persisted steps, token counts, latency, and estimated cost.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.models import AgentRun
from app.db.session import get_session
from app.schemas.api_models import RunResponse
from app.services.run_recorder import get_run, list_runs

router = APIRouter(tags=["runs"])
SessionDep = Annotated[Session, Depends(get_session)]


def _to_run_response(run: AgentRun) -> RunResponse:
    return RunResponse(
        id=run.id,
        question=run.question,
        intent=run.intent,
        provider=run.provider,
        model=run.model,
        status=run.status,
        steps=run.steps,
        final_answer=run.final_answer,
        prompt_tokens=run.prompt_tokens,
        completion_tokens=run.completion_tokens,
        est_cost_usd=run.est_cost_usd,
        latency_ms=run.latency_ms,
        error=run.error,
        created_at=run.created_at,
    )


@router.get("/runs", response_model=list[RunResponse])
def get_runs(session: SessionDep, limit: int = 50) -> list[RunResponse]:
    """List recent agent runs ordered newest first."""
    return [_to_run_response(r) for r in list_runs(session, limit=limit)]


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run_detail(run_id: int, session: SessionDep) -> RunResponse:
    """Return full execution trace and metrics for one agent run."""
    run = get_run(session, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found.")
    return _to_run_response(run)
