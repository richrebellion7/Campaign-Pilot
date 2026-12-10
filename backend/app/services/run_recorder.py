"""
Persistence service for recording `agent_runs` execution traces, tokens, latency, and cost.

Role in the system : Called by `routes_chat.py` and `routes_runs.py` to log every run.
Read this after    : backend/app/db/models.py
Key functions      : create_run_record, complete_run_record, fail_run_record, get_run, list_runs
Design notes       : Creates the `agent_runs` row before streaming begins so the SSE
                     `run_started` event carries a real database `run_id` immediately.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import OrchestratorResult
from app.db.models import AgentRun


def create_run_record(
    session: Session,
    question: str,
    provider: str,
    model: str,
) -> AgentRun:
    """Insert an initial `running` AgentRun row and return it with its generated ID."""
    run = AgentRun(
        question=question,
        intent="unknown",
        provider=provider,
        model=model,
        status="running",
        steps=[],
    )
    session.add(run)
    session.flush()
    return run


def complete_run_record(
    session: Session,
    run_id: int,
    result: OrchestratorResult,
) -> AgentRun:
    """Update an AgentRun row with final intent, steps, answer, tokens, cost, and latency."""
    run = session.get(AgentRun, run_id)
    if run is None:
        raise ValueError(f"AgentRun {run_id} not found.")

    exec_res = result.execution
    run.intent = result.intent
    run.provider = result.provider
    run.model = result.model
    run.status = exec_res.status
    run.steps = exec_res.steps
    run.final_answer = exec_res.answer.model_dump()
    run.prompt_tokens = exec_res.prompt_tokens
    run.completion_tokens = exec_res.completion_tokens
    run.est_cost_usd = exec_res.est_cost_usd
    run.latency_ms = exec_res.latency_ms
    run.error = exec_res.error
    session.flush()
    return run


def fail_run_record(
    session: Session,
    run_id: int,
    error_message: str,
    latency_ms: int = 0,
) -> AgentRun:
    """Mark an AgentRun row as failed when an unexpected exception occurs."""
    run = session.get(AgentRun, run_id)
    if run is None:
        raise ValueError(f"AgentRun {run_id} not found.")
    run.status = "failed"
    run.error = error_message
    run.latency_ms = latency_ms
    session.flush()
    return run


def get_run(session: Session, run_id: int) -> AgentRun | None:
    """Fetch a single AgentRun by primary key."""
    return session.get(AgentRun, run_id)


def list_runs(session: Session, limit: int = 50) -> list[AgentRun]:
    """Return recent AgentRun records ordered newest first."""
    stmt = select(AgentRun).order_by(AgentRun.id.desc()).limit(limit)
    return list(session.scalars(stmt).all())
