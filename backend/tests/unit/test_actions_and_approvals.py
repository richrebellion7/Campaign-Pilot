"""
Unit tests for actions_server bounds and approval_service state transitions.

Role in the system : Verifies M6 safety bounds (change_pct, evidence, S2 block, single pending)
                     and atomic approval/rejection audit + insight creation.
Read this after    : backend/app/mcp_servers/actions_server.py,
                     backend/app/services/approval_service.py
Key functions      : test_propose_action_enforces_bounds_and_guardrails,
                     test_actions_server_has_no_apply_tool,
                     test_approve_and_reject_action_lifecycle
Design notes       : Uses in-memory SQLite and HashingEmbedder for fast, deterministic tests.
"""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActionAuditLog, Campaign
from app.mcp_servers.actions_server import ActionProposalError, propose_action_data
from app.mcp_servers.actions_server import mcp as actions_mcp
from app.memory.embedder import HashingEmbedder
from app.memory.faiss_store import FaissStore
from app.services.approval_service import ApprovalError, approve_action, reject_action


async def test_actions_server_has_no_apply_tool() -> None:
    """Verify actions MCP server exposes propose_action and intentionally NO apply tool."""
    tools = await actions_mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {"propose_action"}


def test_propose_action_enforces_bounds_and_guardrails(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify bounds (+/-30%), required evidence, duplicate pending, and S2 protection."""
    session, gt = seeded_session
    s3_id = gt["scenarios"]["S3"]["campaign_id"]
    s2_id = gt["scenarios"]["S2"]["campaign_id"]
    s1_id = gt["scenarios"]["S1"]["campaign_id"]

    # Exceeding +/-30% is rejected.
    with pytest.raises(ActionProposalError, match="exceeds"):
        propose_action_data(
            session,
            campaign_id=s3_id,
            action_type="increase_budget",
            change_pct=45.0,
            rationale="Scale winner.",
            evidence=[{"metric": "roas", "value": 8.0, "period": "last_30d"}],
        )

    # Empty evidence is rejected.
    with pytest.raises(ActionProposalError, match="evidence"):
        propose_action_data(
            session,
            campaign_id=s3_id,
            action_type="increase_budget",
            change_pct=15.0,
            rationale="Scale winner.",
            evidence=[],
        )

    # Scaling S2 (suspected tracking failure) is blocked.
    with pytest.raises(ActionProposalError, match="tracking failure"):
        propose_action_data(
            session,
            campaign_id=s2_id,
            action_type="increase_budget",
            change_pct=10.0,
            rationale="Increase spend.",
            evidence=[{"metric": "spend", "value": 5000.0, "period": "last_10d"}],
        )

    # Valid proposal succeeds and blocks duplicate pending proposals for the same campaign.
    created = propose_action_data(
        session,
        campaign_id=s1_id,
        action_type="decrease_budget",
        change_pct=20.0,
        rationale="CPA spiked 3x.",
        evidence=[{"metric": "cpa", "value": 95.0, "period": "last_21d"}],
        confidence="high",
    )
    assert created.status == "pending"
    assert created.params["change_pct"] == -20.0

    with pytest.raises(ActionProposalError, match="pending action"):
        propose_action_data(
            session,
            campaign_id=s1_id,
            action_type="pause_campaign",
            rationale="Duplicate proposal.",
            evidence=[{"metric": "cpa", "value": 95.0, "period": "last_21d"}],
        )


def test_approve_and_reject_action_lifecycle(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify approve -> applied -> audit log -> FAISS insight and reject with note."""
    session, gt = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)

    s3_id = gt["scenarios"]["S3"]["campaign_id"]
    s4_id = gt["scenarios"]["S4"]["campaign_id"]
    campaign_s3 = session.get(Campaign, s3_id)
    assert campaign_s3 is not None
    original_budget = campaign_s3.daily_budget

    prop = propose_action_data(
        session,
        campaign_id=s3_id,
        action_type="increase_budget",
        change_pct=20.0,
        rationale="ROAS is 2x channel average.",
        evidence=[{"metric": "roas", "value": 8.2, "period": "last_30d"}],
        confidence="high",
    )
    applied = approve_action(session, prop.action_id, actor="owner", store=store)
    assert applied.status == "applied"
    assert campaign_s3.daily_budget == pytest.approx(round(original_budget * 1.20, 2))

    events = list(
        session.scalars(
            select(ActionAuditLog.event).where(ActionAuditLog.action_id == prop.action_id)
        ).all()
    )
    assert events == ["action_proposed", "action_approved", "action_applied"]

    # Approving an already applied action fails.
    with pytest.raises(ApprovalError, match="expected 'pending'"):
        approve_action(session, prop.action_id)

    # Rejecting records reviewer note in FAISS memory.
    prop2 = propose_action_data(
        session,
        campaign_id=s4_id,
        action_type="decrease_budget",
        change_pct=15.0,
        rationale="Saturation detected.",
        evidence=[{"metric": "spend", "value": 20000.0, "period": "last_21d"}],
    )
    rejected = reject_action(
        session,
        prop2.action_id,
        note="Keep ABM budget steady until Q1 renewal.",
        store=store,
    )
    assert rejected.status == "rejected"
    hits = store.search("Q1 renewal ABM budget", client_id=2, top_k=3)
    assert any("Q1 renewal" in hit.text for hit in hits)
