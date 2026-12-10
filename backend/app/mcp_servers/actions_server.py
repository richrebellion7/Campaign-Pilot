"""
FastMCP stdio server exposing bounded action proposals (`actions`).

Role in the system : Allows the Recommender agent to propose bounded budget/status actions as
                     `pending` rows, while strictly forbidding direct execution.
Read this after    : backend/app/schemas/tool_models.py
Key functions      : propose_action_data, propose_action
Design notes       : Intentionally has NO apply tool. Enforces MAX_BUDGET_CHANGE_PCT bounds,
                     non-empty evidence, active campaign checks, single pending-action guard,
                     and blocks scaling up campaigns with suspected tracking failure (S2).
                     Runnable standalone via `python -m app.mcp_servers.actions_server`.
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ActionAuditLog, Campaign, DailyMetric, ProposedAction
from app.db.session import session_scope
from app.schemas.tool_models import EvidenceItem, ProposedActionOutput

mcp = FastMCP("actions")

ActionType = Literal["increase_budget", "decrease_budget", "pause_campaign", "shift_budget"]
ConfidenceLevel = Literal["low", "medium", "high"]


class ActionProposalError(ValueError):
    """Raised when a proposed action violates policy bounds or campaign state rules."""


def _has_suspected_tracking_failure(session: Session, campaign_id: int) -> bool:
    """Return True if the campaign spent money over its last 10 days with 0 conversions."""
    recent_rows = list(
        session.scalars(
            select(DailyMetric)
            .where(DailyMetric.campaign_id == campaign_id)
            .order_by(DailyMetric.date.desc())
            .limit(10)
        ).all()
    )
    if len(recent_rows) < 7:
        return False
    total_spend = sum(r.spend for r in recent_rows)
    total_conv = sum(r.conversions for r in recent_rows)
    return total_spend > 0 and total_conv == 0


def _validate_bounds_and_state(
    session: Session,
    campaign: Campaign,
    action_type: ActionType,
    change_pct: float | None,
    to_campaign_id: int | None,
    validated_evidence: list[EvidenceItem],
) -> dict[str, Any]:
    """Validate business bounds, evidence requirement, and campaign eligibility."""
    max_pct = get_settings().max_budget_change_pct
    if not validated_evidence:
        raise ActionProposalError("At least one evidence item is required.")

    existing_pending = session.scalar(
        select(ProposedAction.id).where(
            ProposedAction.campaign_id == campaign.id,
            ProposedAction.status == "pending",
        )
    )
    if existing_pending is not None:
        raise ActionProposalError(
            f"Campaign {campaign.id} already has pending action {existing_pending}."
        )

    if action_type in ("pause_campaign", "decrease_budget") and campaign.status != "active":
        raise ActionProposalError(f"Campaign {campaign.id} must be active for '{action_type}'.")

    params: dict[str, Any] = {}
    if action_type == "pause_campaign":
        return params

    if change_pct is None or change_pct == 0:
        raise ActionProposalError(f"Non-zero change_pct is required for '{action_type}'.")
    if abs(change_pct) > max_pct:
        raise ActionProposalError(f"change_pct ({change_pct}%) exceeds +/-{max_pct}% limit.")

    if action_type == "increase_budget":
        if change_pct < 0:
            raise ActionProposalError("increase_budget requires positive change_pct.")
        if _has_suspected_tracking_failure(session, campaign.id):
            raise ActionProposalError(
                f"Cannot increase budget on campaign {campaign.id}: suspected tracking failure."
            )
    elif action_type == "decrease_budget":
        # Normalize decrease magnitude to negative change_pct for clarity in DB params.
        change_pct = -abs(change_pct)
    elif action_type == "shift_budget":
        if to_campaign_id is None or to_campaign_id == campaign.id:
            raise ActionProposalError("shift_budget requires a distinct target to_campaign_id.")
        target = session.get(Campaign, to_campaign_id)
        if target is None or target.status != "active":
            raise ActionProposalError(f"Target campaign {to_campaign_id} not found or inactive.")
        if _has_suspected_tracking_failure(session, to_campaign_id):
            raise ActionProposalError(
                f"Cannot shift budget to campaign {to_campaign_id}: suspected tracking failure."
            )
        change_pct = abs(change_pct)
        params["to_campaign_id"] = to_campaign_id

    params["change_pct"] = round(float(change_pct), 2)
    return params


def propose_action_data(
    session: Session,
    campaign_id: int,
    action_type: ActionType,
    rationale: str,
    evidence: list[dict[str, Any]],
    confidence: ConfidenceLevel = "medium",
    change_pct: float | None = None,
    to_campaign_id: int | None = None,
    run_id: int | None = None,
) -> ProposedActionOutput:
    """Validate and insert a pending ProposedAction plus an audit log event."""
    campaign = session.get(Campaign, campaign_id)
    if campaign is None:
        raise ActionProposalError(f"Campaign {campaign_id} does not exist.")

    validated_evidence = [EvidenceItem.model_validate(item) for item in evidence]
    params = _validate_bounds_and_state(
        session=session,
        campaign=campaign,
        action_type=action_type,
        change_pct=change_pct,
        to_campaign_id=to_campaign_id,
        validated_evidence=validated_evidence,
    )

    action = ProposedAction(
        run_id=run_id,
        campaign_id=campaign.id,
        action_type=action_type,
        params=params,
        rationale=rationale.strip(),
        evidence=[item.model_dump() for item in validated_evidence],
        confidence=confidence,
        status="pending",
    )
    session.add(action)
    session.flush()

    session.add(
        ActionAuditLog(
            action_id=action.id,
            event="action_proposed",
            actor="recommender_agent",
            before=None,
            after={
                "status": "pending",
                "action_type": action_type,
                "params": params,
            },
        )
    )
    session.flush()

    return ProposedActionOutput(
        action_id=action.id,
        campaign_id=action.campaign_id,
        action_type=action_type,
        status="pending",
        params=params,
        rationale=action.rationale,
        evidence=validated_evidence,
        confidence=confidence,
    )


@mcp.tool()
def propose_action(
    campaign_id: int,
    action_type: ActionType,
    rationale: str,
    evidence: list[dict[str, Any]],
    confidence: ConfidenceLevel = "medium",
    change_pct: float | None = None,
    to_campaign_id: int | None = None,
) -> dict[str, Any]:
    """Propose a bounded budget or status change awaiting human approval.

    Never applies the change directly. Requires at least one evidence dict containing
    `metric`, `value`, and `period` (plus optional `insight_id`). `change_pct` must be
    within +/-30%.
    """
    try:
        with session_scope() as session:
            result = propose_action_data(
                session=session,
                campaign_id=campaign_id,
                action_type=action_type,
                rationale=rationale,
                evidence=evidence,
                confidence=confidence,
                change_pct=change_pct,
                to_campaign_id=to_campaign_id,
            )
            return result.model_dump()
    except Exception as exc:
        return {"error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
