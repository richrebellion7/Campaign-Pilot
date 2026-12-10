"""
Human-in-the-loop approval service applying approved actions and logging audit trails.

Role in the system : Sole component allowed to mutate campaign budgets/statuses from agent
                     proposals; records audit logs and writes outcomes to FAISS insight memory.
Read this after    : backend/app/mcp_servers/actions_server.py, backend/app/memory/insight_writer.py
Key functions      : list_actions, approve_action, reject_action
Design notes       : Enforces atomic pending -> approved -> applied transitions inside a single
                     DB session so campaign updates, audit logs, and insights stay consistent.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActionAuditLog, Campaign, ProposedAction
from app.memory.faiss_store import FaissStore
from app.memory.insight_writer import (
    record_approved_action_insight,
    record_rejected_action_insight,
)


class ApprovalError(ValueError):
    """Raised when an approval or rejection request is invalid for the action state."""


def list_actions(session: Session, status: str | None = None) -> list[ProposedAction]:
    """Return proposed actions ordered newest first, optionally filtered by status."""
    stmt = select(ProposedAction).order_by(ProposedAction.id.desc())
    if status:
        stmt = stmt.where(ProposedAction.status == status)
    return list(session.scalars(stmt).all())


def _snapshot_campaign(campaign: Campaign) -> dict[str, Any]:
    return {
        "campaign_id": campaign.id,
        "daily_budget": campaign.daily_budget,
        "status": campaign.status,
    }


def _apply_budget_mutation(session: Session, action: ProposedAction, campaign: Campaign) -> None:
    """Mutate campaign daily_budget or status according to the approved action_type."""
    pct = float(action.params.get("change_pct", 0.0))

    if action.action_type == "pause_campaign":
        campaign.status = "paused"
    elif action.action_type == "increase_budget":
        campaign.daily_budget = round(campaign.daily_budget * (1.0 + abs(pct) / 100.0), 2)
    elif action.action_type == "decrease_budget":
        factor = max(0.05, 1.0 - abs(pct) / 100.0)
        campaign.daily_budget = round(campaign.daily_budget * factor, 2)
    elif action.action_type == "shift_budget":
        to_id = action.params.get("to_campaign_id")
        target = session.get(Campaign, to_id)
        if target is None:
            raise ApprovalError(f"Target campaign {to_id} not found.")
        delta = round(campaign.daily_budget * (abs(pct) / 100.0), 2)
        campaign.daily_budget = round(max(1.0, campaign.daily_budget - delta), 2)
        target.daily_budget = round(target.daily_budget + delta, 2)
    else:
        raise ApprovalError(f"Unsupported action_type: {action.action_type}")


def approve_action(
    session: Session,
    action_id: int,
    actor: str = "human_reviewer",
    note: str | None = None,
    store: FaissStore | None = None,
) -> ProposedAction:
    """Approve a pending action, apply its change to the DB, log audit trail, and write insight."""
    action = session.get(ProposedAction, action_id)
    if action is None:
        raise ApprovalError(f"Action {action_id} not found.")
    if action.status != "pending":
        raise ApprovalError(f"Action {action_id} is '{action.status}', expected 'pending'.")

    campaign = session.get(Campaign, action.campaign_id)
    if campaign is None:
        raise ApprovalError(f"Campaign {action.campaign_id} not found.")

    now = datetime.now(UTC)
    before = _snapshot_campaign(campaign)

    action.status = "approved"
    action.decided_at = now
    action.decision_note = note
    session.add(
        ActionAuditLog(
            action_id=action.id,
            event="action_approved",
            actor=actor,
            timestamp=now,
            before={"status": "pending"},
            after={"status": "approved", "note": note},
        )
    )

    _apply_budget_mutation(session, action, campaign)
    action.status = "applied"
    action.applied_at = now
    after = _snapshot_campaign(campaign)

    session.add(
        ActionAuditLog(
            action_id=action.id,
            event="action_applied",
            actor=actor,
            timestamp=now,
            before=before,
            after=after,
        )
    )
    session.flush()

    record_approved_action_insight(session, action, campaign, store=store)
    return action


def reject_action(
    session: Session,
    action_id: int,
    note: str | None = None,
    actor: str = "human_reviewer",
    store: FaissStore | None = None,
) -> ProposedAction:
    """Reject a pending action, record reviewer note in audit log, and store insight."""
    action = session.get(ProposedAction, action_id)
    if action is None:
        raise ApprovalError(f"Action {action_id} not found.")
    if action.status != "pending":
        raise ApprovalError(f"Action {action_id} is '{action.status}', expected 'pending'.")

    campaign = session.get(Campaign, action.campaign_id)
    if campaign is None:
        raise ApprovalError(f"Campaign {action.campaign_id} not found.")

    now = datetime.now(UTC)
    action.status = "rejected"
    action.decided_at = now
    action.decision_note = note

    session.add(
        ActionAuditLog(
            action_id=action.id,
            event="action_rejected",
            actor=actor,
            timestamp=now,
            before={"status": "pending"},
            after={"status": "rejected", "note": note},
        )
    )
    session.flush()

    record_rejected_action_insight(session, action, campaign, note=note, store=store)
    return action
