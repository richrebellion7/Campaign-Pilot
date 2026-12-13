"""
Service layer for generating, rendering, and listing idempotent weekly client reports.

Role in the system : Used by `routes_reports.py` and `weekly_report_scheduler.py`.
Read this after    : backend/app/mcp_servers/reporting_server.py
Key functions      : default_week_start, render_weekly_report_markdown,
                     generate_weekly_report_for_client, list_reports, get_report
Design notes       : Idempotent per `(client_id, period_start, period_end)` so re-running the
                     weekly scheduler or clicking Generate twice for the same week is safe.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Campaign, DailyMetric, Report
from app.mcp_servers.reporting_queries import build_weekly_report_payload
from app.mcp_servers.reporting_server import deliver_report, save_report_record
from app.memory.faiss_store import FaissStore
from app.schemas.tool_models import WeeklyReportSummary


def default_week_start(session: Session, client_id: int) -> date:
    """Determine the Monday start date of the most recent complete 7-day data window."""
    max_date = session.scalar(
        select(func.max(DailyMetric.date))
        .join(Campaign, Campaign.id == DailyMetric.campaign_id)
        .where(Campaign.client_id == client_id)
    )
    anchor = max_date or (date.today() - timedelta(days=1))
    return anchor - timedelta(days=6)


def list_reports(session: Session, client_id: int | None = None) -> list[Report]:
    """Return saved weekly reports ordered newest first."""
    stmt = select(Report).order_by(Report.id.desc())
    if client_id is not None:
        stmt = stmt.where(Report.client_id == client_id)
    return list(session.scalars(stmt).all())


def get_report(session: Session, report_id: int) -> Report | None:
    """Return a single Report by ID or None if absent."""
    return session.get(Report, report_id)


def render_weekly_report_markdown(summary: WeeklyReportSummary) -> str:
    """Render a deterministic Markdown weekly report covering all PRD Section 15 sections."""
    k = summary.kpis
    lines = [
        f"# Weekly Performance Report — {summary.client_name}",
        f"**Period:** {summary.period_start.isoformat()} to {summary.period_end.isoformat()}",
        "",
        "## Headline KPIs & Week-over-Week Change",
        f"- **Spend:** ${k['spend']:,.2f} (WoW: {k.get('wow_spend_pct')}%)",
        f"- **Conversions:** {k['conversions']} (WoW: {k.get('wow_conversions_pct')}%)",
        f"- **Revenue:** ${k['revenue']:,.2f}",
        f"- **CPA:** {k.get('cpa')} (WoW: {k.get('wow_cpa_pct')}%)",
        f"- **ROAS:** {k.get('roas')} (WoW: {k.get('wow_roas_pct')}%)",
        "",
        "## Top 3 Campaigns",
    ]
    for camp in summary.top_campaigns:
        lines.append(
            f"- **{camp['campaign_name']}** ({camp['channel']}): "
            f"ROAS {camp['roas']}, Spend ${camp['spend']:,.2f}, Conversions {camp['conversions']}"
        )

    lines.extend(["", "## Bottom 3 Campaigns"])
    for camp in summary.bottom_campaigns:
        lines.append(
            f"- **{camp['campaign_name']}** ({camp['channel']}): "
            f"ROAS {camp['roas']}, Spend ${camp['spend']:,.2f}, Conversions {camp['conversions']}"
        )

    lines.extend(["", "## Anomalies Detected"])
    if summary.anomalies:
        for anom in summary.anomalies:
            lines.append(f"- **[{anom.severity.upper()}] {anom.campaign_name}:** {anom.summary}")
    else:
        lines.append("- No anomalies detected.")

    lines.extend(["", "## Recommended Actions (Pending Human Approval)"])
    if summary.pending_actions:
        for act in summary.pending_actions:
            lines.append(
                f"- **Action #{act['action_id']}** ({act['action_type']} on "
                f"{act['campaign_name']}): {act['rationale']} [Review in /approvals]"
            )
    else:
        lines.append("- No pending actions awaiting approval.")

    lines.extend(["", "## Notes from Past Insights"])
    if summary.related_insights:
        for ins in summary.related_insights:
            lines.append(f"- (Insight #{ins.insight_id}, {ins.source}): {ins.text}")
    else:
        lines.append("- No related historical insights found.")

    return "\n".join(lines) + "\n"


def generate_weekly_report_for_client(
    session: Session,
    client_id: int,
    week_start: date | None = None,
    store: FaissStore | None = None,
    settings: Settings | None = None,
    force: bool = False,
) -> tuple[Report, bool, dict[str, Any]]:
    """Generate and deliver a client weekly report idempotently (or refresh when `force=True`).

    Returns:
        Tuple of `(report, created_new, delivery_info)`. If a report already exists for
        the same `(client_id, period_start, period_end)` and `force=False`, returns it
        without duplicating. When `force=True`, recomputes the report from latest DB rows.
    """
    start_dt = week_start or default_week_start(session, client_id)
    end_dt = start_dt + timedelta(days=6)

    existing = session.scalar(
        select(Report).where(
            Report.client_id == client_id,
            Report.period_start == start_dt,
            Report.period_end == end_dt,
        )
    )
    if existing is not None and not force:
        return (
            existing,
            False,
            {"report_id": existing.id, "delivered_via": existing.delivered_via, "skipped": True},
        )

    summary = build_weekly_report_payload(session, client_id, start_dt, store=store)
    markdown = render_weekly_report_markdown(summary)
    if existing is not None:
        existing.markdown_body = markdown
        session.flush()
        delivery = deliver_report(
            session, client_id=client_id, report_id=existing.id, settings=settings
        )
        return existing, False, {**delivery, "refreshed": True}

    report = save_report_record(
        session=session,
        client_id=client_id,
        period_start=start_dt,
        period_end=end_dt,
        markdown_body=markdown,
        store=store,
    )
    delivery = deliver_report(session, client_id=client_id, report_id=report.id, settings=settings)
    return report, True, delivery
