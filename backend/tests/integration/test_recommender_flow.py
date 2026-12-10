"""
Integration test for Recommender -> propose_action -> approve -> apply -> FAISS memory.

Role in the system : Verifies M6 full end-to-end human-in-the-loop recommendation lifecycle.
Read this after    : backend/app/agents/recommender_agent.py,
                     backend/app/services/approval_service.py
Key functions      : test_recommender_propose_approve_apply_writes_memory
Design notes       : Uses FakeChatModel and in-memory tools bound to the seeded SQLite DB.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool, tool
from sqlalchemy.orm import Session

from app.agents.recommender_agent import run_recommender
from app.db.models import Campaign, ProposedAction
from app.mcp_servers.actions_server import propose_action_data
from app.mcp_servers.anomaly_detector import detect_anomalies_data
from app.memory.embedder import HashingEmbedder
from app.memory.faiss_store import FaissStore
from app.services.approval_service import approve_action
from tests.conftest import FakeChatModel


async def test_recommender_propose_approve_apply_writes_memory(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify recommendation creates pending action, then human approval updates DB & FAISS."""
    session, gt = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)
    s1_id = gt["scenarios"]["S1"]["campaign_id"]

    @tool
    def detect_anomalies(client_id: int) -> list[dict[str, Any]]:
        """Detect campaign anomalies for a client."""
        return [a.model_dump() for a in detect_anomalies_data(session, client_id=client_id)]

    @tool
    def propose_action(
        campaign_id: int,
        action_type: str,
        rationale: str,
        evidence: list[dict[str, Any]],
        confidence: str = "medium",
        change_pct: float | None = None,
    ) -> dict[str, Any]:
        """Propose a bounded budget action."""
        res = propose_action_data(
            session=session,
            campaign_id=campaign_id,
            action_type=action_type,  # type: ignore[arg-type]
            rationale=rationale,
            evidence=evidence,
            confidence=confidence,  # type: ignore[arg-type]
            change_pct=change_pct,
        )
        return res.model_dump()

    tools: list[BaseTool] = [detect_anomalies, propose_action]
    fake_llm = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"id": "rec_1", "name": "detect_anomalies", "args": {"client_id": 1}}],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "rec_2",
                        "name": "propose_action",
                        "args": {
                            "campaign_id": s1_id,
                            "action_type": "decrease_budget",
                            "change_pct": 25.0,
                            "rationale": "Creative fatigue drove CPA up ~3x in last 21 days.",
                            "evidence": [{"metric": "cpa", "value": 88.5, "period": "last_21d"}],
                            "confidence": "high",
                        },
                    }
                ],
            ),
            AIMessage(
                content=json.dumps(
                    {
                        "answer_text": "Proposed a 25% budget reduction on Glow Meta Prospecting.",
                        "key_figures": {"cpa_last_21d": 88.5},
                        "referenced_campaign_ids": [s1_id],
                        "caveats": [],
                        "proposed_action_ids": [],
                    }
                )
            ),
        ]
    )

    result = await run_recommender(
        "What budget changes should we make for Glow Botanics?",
        chat_model=fake_llm,
        tools=tools,
    )
    assert result.status == "completed"
    assert len(result.answer.proposed_action_ids) == 1
    action_id = result.answer.proposed_action_ids[0]

    # Confirm the action is still pending until a human approves.
    pending = session.get(ProposedAction, action_id)
    assert pending is not None
    assert pending.status == "pending"

    camp = session.get(Campaign, s1_id)
    assert camp is not None
    old_budget = camp.daily_budget

    # Human clicks Approve -> DB updated -> insight stored in FAISS.
    applied = approve_action(session, action_id, actor="agency_owner", store=store)
    assert applied.status == "applied"
    assert camp.daily_budget == pytest.approx(round(old_budget * 0.75, 2))

    matches = store.search("creative fatigue CPA", client_id=1, top_k=3)
    assert any("Approved decrease_budget" in m.text for m in matches)
