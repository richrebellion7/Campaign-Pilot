"""
Streaming Server-Sent Events (SSE) chat endpoint invoking the LangGraph orchestrator.

Role in the system : Primary user-facing endpoint at `POST /api/chat`.
Read this after    : backend/app/agents/orchestrator.py, backend/app/services/run_recorder.py
Key functions      : chat_stream
Design notes       : Emits SSE events (`run_started`, `tool_call`, `tool_result`,
                     `final_answer`, `error`, `run_finished`) over an async queue while
                     persisting the complete run trace in `agent_runs`.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.agents.orchestrator import run_orchestrator
from app.db.session import get_session
from app.llm.provider_factory import get_active_provider_config
from app.schemas.api_models import ChatRequest
from app.services.run_recorder import complete_run_record, create_run_record, fail_run_record

router = APIRouter(tags=["chat"])
SessionDep = Annotated[Session, Depends(get_session)]


def _sse_payload(data: dict[str, Any]) -> str:
    return json.dumps(data, default=str)


@router.post("/chat")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    session: SessionDep,
) -> EventSourceResponse:
    """Run the LangGraph orchestrator and stream SSE lifecycle events to the UI."""
    provider_name, model_name = get_active_provider_config()
    run = create_run_record(
        session=session,
        question=body.question,
        provider=provider_name,
        model=model_name,
    )
    session.commit()
    run_id = run.id

    test_chat_model = getattr(request.app.state, "chat_model_override", None)
    test_tools = getattr(request.app.state, "tools_by_role_override", None)

    async def event_generator() -> AsyncGenerator[dict[str, str], None]:
        queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

        async def on_event(event_name: str, payload: dict[str, Any]) -> None:
            await queue.put((event_name, payload))

        async def _run_pipeline() -> None:
            try:
                await queue.put(
                    (
                        "run_started",
                        {
                            "run_id": run_id,
                            "provider": provider_name,
                            "model": model_name,
                        },
                    )
                )
                result = await run_orchestrator(
                    question=body.question,
                    client_id=body.client_id,
                    chat_model=test_chat_model,
                    tools_by_role=test_tools,
                    on_event=on_event,
                )
                complete_run_record(session, run_id, result)
                session.commit()
                await queue.put(
                    (
                        "final_answer",
                        {
                            "run_id": run_id,
                            "intent": result.intent,
                            "status": result.execution.status,
                            "answer": result.execution.answer.model_dump(),
                            "prompt_tokens": result.execution.prompt_tokens,
                            "completion_tokens": result.execution.completion_tokens,
                            "est_cost_usd": result.execution.est_cost_usd,
                            "latency_ms": result.execution.latency_ms,
                        },
                    )
                )
            except Exception as exc:
                session.rollback()
                fail_run_record(session, run_id, str(exc))
                session.commit()
                await queue.put(("error", {"run_id": run_id, "message": str(exc)}))
            finally:
                await queue.put(("run_finished", {"run_id": run_id}))
                await queue.put(None)

        task = asyncio.create_task(_run_pipeline())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                event_name, payload = item
                yield {"event": event_name, "data": _sse_payload(payload)}
        finally:
            if not task.done():
                task.cancel()

    return EventSourceResponse(event_generator())
