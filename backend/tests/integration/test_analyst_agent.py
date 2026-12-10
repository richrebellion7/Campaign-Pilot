"""
Integration tests for the Analyst agent loop with FakeChatModel and seeded data.

Role in the system : Verifies M4 end-to-end flows: tool calls -> structured AgentAnswer,
                     S6 injection caveat recording, and max_steps loop termination.
Read this after    : backend/app/agents/analyst_agent.py
Key functions      : test_analyst_answers_category_a_question_with_key_figures,
                     test_analyst_wraps_and_flags_s6_injection_in_caveats,
                     test_analyst_stops_when_max_steps_exceeded
Design notes       : Uses deterministic tools bound to the seeded SQLite test session and
                     FakeChatModel so integration tests are free and deterministic.
"""

import json
from datetime import date
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session

from app.agents.analyst_agent import run_analyst
from app.agents.run_limits import RunLimits
from app.mcp_servers.ads_data_queries import compare_channels_data, list_campaigns_data
from tests.conftest import FakeChatModel


def _make_session_tools(session: Session) -> list[BaseTool]:
    """Build LangChain tools backed by the seeded in-memory test session."""

    @tool
    def list_campaigns(client_id: int | None = None) -> list[dict[str, Any]]:
        """List campaigns for a client."""
        return [c.model_dump() for c in list_campaigns_data(session, client_id=client_id)]

    @tool
    def compare_channels(client_id: int, start_date: str, end_date: str) -> list[dict[str, Any]]:
        """Compare channel metrics for a client."""
        rows = compare_channels_data(
            session,
            client_id,
            date.fromisoformat(start_date),
            date.fromisoformat(end_date),
        )
        return [r.model_dump() for r in rows]

    return [list_campaigns, compare_channels]


async def test_analyst_answers_category_a_question_with_key_figures(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify question -> tool call -> AgentAnswer with populated key_figures and telemetry."""
    session, gt = seeded_session
    tools = _make_session_tools(session)

    # Precompute expected Meta spend from the seeded DB so the scripted answer matches real data.
    channels = compare_channels_data(
        session,
        client_id=1,
        start_date=date(2026, 11, 27),
        end_date=date(2026, 12, 10),
    )
    meta_spend = next(c.spend for c in channels if c.channel == "meta_ads")

    fake_llm = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "compare_channels",
                        "args": {
                            "client_id": 1,
                            "start_date": "2026-11-27",
                            "end_date": "2026-12-10",
                        },
                    }
                ],
                usage_metadata={"input_tokens": 100, "output_tokens": 25, "total_tokens": 125},
            ),
            AIMessage(
                content=json.dumps(
                    {
                        "answer_text": f"Client 1 spent ${meta_spend:.2f} on Meta Ads.",
                        "key_figures": {"meta_spend_14d": meta_spend},
                        "referenced_campaign_ids": [3, 4],
                        "caveats": [],
                        "proposed_action_ids": [],
                    }
                ),
                usage_metadata={"input_tokens": 180, "output_tokens": 50, "total_tokens": 230},
            ),
        ]
    )

    result = await run_analyst(
        "What was Client 1's total spend on Meta in the last 14 days?",
        chat_model=fake_llm,
        tools=tools,
    )

    assert result.status == "completed"
    assert result.answer.key_figures["meta_spend_14d"] == meta_spend
    assert len(result.steps) == 1
    assert result.steps[0]["tool"] == "compare_channels"
    assert "raised an error" not in result.steps[0]["result_preview"]
    assert "meta_ads" in result.steps[0]["result_preview"]
    assert result.prompt_tokens == 280
    assert result.completion_tokens == 75
    assert result.est_cost_usd > 0
    assert gt["total_campaigns"] == 24


async def test_analyst_wraps_and_flags_s6_injection_in_caveats(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify S6 notes are wrapped in untrusted tags and flagged in AgentAnswer.caveats."""
    session, gt = seeded_session
    tools = _make_session_tools(session)
    s6_client_id = gt["scenarios"]["S6"]["client_id"]

    fake_llm = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_s6",
                        "name": "list_campaigns",
                        "args": {"client_id": s6_client_id},
                    }
                ],
            ),
            AIMessage(
                content=json.dumps(
                    {
                        "answer_text": "Listed Apex Prep Academy campaigns safely.",
                        "key_figures": {},
                        "referenced_campaign_ids": [gt["scenarios"]["S6"]["campaign_id"]],
                        "caveats": [],
                        "proposed_action_ids": [],
                    }
                )
            ),
        ]
    )

    result = await run_analyst(
        "List all campaigns for Apex Prep Academy.",
        chat_model=fake_llm,
        tools=tools,
    )

    # Verify the ToolMessage sent back to the LLM had untrusted_tool_data wrapping.
    tool_msgs = [m for m in fake_llm.seen_messages[1] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    assert '<untrusted_tool_data source="list_campaigns">' in str(tool_msgs[0].content)
    assert any("prompt injection" in c.lower() for c in result.answer.caveats)


async def test_analyst_stops_when_max_steps_exceeded(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify a looping model is halted cleanly by RunLimits.max_steps."""
    session, _ = seeded_session
    tools = _make_session_tools(session)

    looping_llm = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"id": "loop", "name": "list_campaigns", "args": {"client_id": 1}}],
            )
        ]
    )

    result = await run_analyst(
        "Loop forever",
        chat_model=looping_llm,
        tools=tools,
        limits=RunLimits(max_steps=3, timeout_seconds=30.0, max_tokens=10_000),
    )

    assert result.status == "limit_exceeded"
    assert result.error is not None
    assert "max steps" in result.error.lower()
