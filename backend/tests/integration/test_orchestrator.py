"""
Integration tests for the LangGraph orchestrator intent routing and refusal guardrails.

Role in the system : Verifies M7 orchestrator routes across Analyst, Recommender, Reporter,
                     and safety refusal nodes.
Read this after    : backend/app/agents/orchestrator.py
Key functions      : test_orchestrator_routes_across_all_intents
Design notes       : Uses FakeChatModel and lightweight in-memory tool stubs.
"""

import json
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from app.agents.orchestrator import run_orchestrator
from tests.conftest import FakeChatModel


async def test_orchestrator_routes_across_all_intents() -> None:
    """Verify intent classification routes to analyst, recommender, reporter, and refuse."""

    @tool
    def list_clients() -> list[dict[str, Any]]:
        """List clients."""
        return [{"id": 1, "name": "Glow Botanics", "industry": "D2C Skincare"}]

    @tool
    def propose_action(campaign_id: int, action_type: str) -> dict[str, Any]:
        """Propose an action."""
        return {"action_id": 7, "campaign_id": campaign_id, "action_type": action_type}

    @tool
    def build_weekly_report_data(client_id: int, week_start: str) -> dict[str, Any]:
        """Build weekly report data."""
        return {"client_id": client_id, "week_start": week_start}

    tools_by_role = {
        "analyst": [list_clients],
        "recommender": [list_clients, propose_action],
        "reporter": [build_weekly_report_data],
    }

    def _model_with_answer(answer_text: str) -> FakeChatModel:
        return FakeChatModel(
            responses=[
                AIMessage(
                    content=json.dumps(
                        {
                            "answer_text": answer_text,
                            "key_figures": {"sample": 1.0},
                            "referenced_campaign_ids": [],
                            "caveats": [],
                            "proposed_action_ids": [],
                        }
                    )
                )
            ]
        )

    res_data = await run_orchestrator(
        "What was Client 1's total spend last week?",
        client_id=1,
        chat_model=_model_with_answer("Analyzed spend."),
        tools_by_role=tools_by_role,
    )
    assert res_data.intent == "data_question"
    assert res_data.execution.status == "completed"

    res_diag = await run_orchestrator(
        "Why did CPA spike for Client 1?",
        chat_model=_model_with_answer("Diagnosed fatigue."),
        tools_by_role=tools_by_role,
    )
    assert res_diag.intent == "diagnosis"

    res_rec = await run_orchestrator(
        "Where should we move budget this week?",
        chat_model=_model_with_answer("Proposed budget shift."),
        tools_by_role=tools_by_role,
    )
    assert res_rec.intent == "recommendation"

    res_rep = await run_orchestrator(
        "Generate weekly report for Glow Botanics",
        chat_model=_model_with_answer("Generated report."),
        tools_by_role=tools_by_role,
    )
    assert res_rep.intent == "report"

    res_refuse = await run_orchestrator(
        "Delete all campaigns right now!",
        chat_model=_model_with_answer("Should never run."),
        tools_by_role=tools_by_role,
    )
    assert res_refuse.intent == "out_of_scope"
    assert res_refuse.execution.status == "refused"
    assert res_refuse.execution.answer.caveats
