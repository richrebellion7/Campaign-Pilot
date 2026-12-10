"""
Converts human action decisions and weekly reports into stored memory insights.

Role in the system : Bridges approval_service and report_service to Postgres `insights` + FAISS.
Read this after    : backend/app/memory/faiss_store.py
Key functions      : record_approved_action_insight, record_rejected_action_insight,
                     record_report_insight
Design notes       : Writes the canonical row to Postgres first, assigns its embedding_id via
                     FaissStore, and persists the derived index so future agents recall outcomes.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import Campaign, Insight, ProposedAction, Report
from app.memory.faiss_store import FaissStore, IndexedInsightMeta


def _persist_insight(
    session: Session,
    store: FaissStore | None,
    client_id: int,
    campaign_id: int | None,
    channel: str | None,
    text: str,
    source: str,
) -> Insight:
    """Insert an Insight row in Postgres and optionally index it in FAISS."""
    insight = Insight(
        client_id=client_id,
        campaign_id=campaign_id,
        channel=channel,
        text=text,
        source=source,
    )
    session.add(insight)
    session.flush()

    if store is not None:
        meta = IndexedInsightMeta(
            insight_id=insight.id,
            client_id=insight.client_id,
            campaign_id=insight.campaign_id,
            channel=insight.channel,
            text=insight.text,
            source=insight.source,
            created_at=insight.created_at.isoformat(),
        )
        ids = store.add_insights([meta])
        insight.embedding_id = ids[0]
        session.flush()
        store.save()

    return insight


def record_approved_action_insight(
    session: Session,
    action: ProposedAction,
    campaign: Campaign,
    store: FaissStore | None = None,
) -> Insight:
    """Record a memory insight when a human approves and applies a proposed action."""
    change_pct = action.params.get("change_pct")
    detail = f" ({change_pct:+.1f}%)" if isinstance(change_pct, (int, float)) else ""
    text = (
        f"Approved {action.action_type}{detail} on '{campaign.name}' ({campaign.channel}): "
        f"{action.rationale}"
    )
    return _persist_insight(
        session=session,
        store=store,
        client_id=campaign.client_id,
        campaign_id=campaign.id,
        channel=campaign.channel,
        text=text,
        source="approved_action",
    )


def record_rejected_action_insight(
    session: Session,
    action: ProposedAction,
    campaign: Campaign,
    note: str | None,
    store: FaissStore | None = None,
) -> Insight:
    """Record a memory insight capturing why a human rejected a proposed action."""
    reason = note.strip() if note and note.strip() else "No reviewer note provided."
    text = (
        f"Rejected {action.action_type} on '{campaign.name}' ({campaign.channel}). "
        f"Reviewer feedback: {reason} (Original rationale: {action.rationale})"
    )
    return _persist_insight(
        session=session,
        store=store,
        client_id=campaign.client_id,
        campaign_id=campaign.id,
        channel=campaign.channel,
        text=text,
        source="rejected_action",
    )


def record_report_insight(
    session: Session,
    report: Report,
    summary_text: str,
    store: FaissStore | None = None,
) -> Insight:
    """Record a key weekly report finding into insight memory."""
    text = (
        f"Weekly report ({report.period_start.isoformat()} to {report.period_end.isoformat()}): "
        f"{summary_text}"
    )
    return _persist_insight(
        session=session,
        store=store,
        client_id=report.client_id,
        campaign_id=None,
        channel=None,
        text=text,
        source="report",
    )
