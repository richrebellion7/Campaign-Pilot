"""
FastMCP stdio server for weekly report data aggregation, persistence, and delivery (`reporting`).

Role in the system : Gives the Reporter agent and report_service deterministic report data,
                     report persistence, and Slack/outbox delivery tools.
Read this after    : backend/app/mcp_servers/ads_data_queries.py
Key functions      : build_weekly_report_payload, save_report_record, deliver_report,
                     build_weekly_report_data, save_report, post_report
Design notes       : Keeps all KPI and WoW% math deterministic; delivers to Slack webhook when
                     configured, otherwise writes Markdown files to `Settings.outbox_dir`.
                     Runnable standalone via `python -m app.mcp_servers.reporting_server`.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.metrics import compute_derived_metrics, safe_divide
from app.db.models import Campaign, Client, DailyMetric, ProposedAction, Report
from app.db.session import session_scope
from app.mcp_servers.anomaly_detector import detect_anomalies_data
from app.mcp_servers.memory_server import search_past_insights_data
from app.memory.faiss_store import FaissStore
from app.memory.insight_writer import record_report_insight
from app.schemas.tool_models import InsightMatch, WeeklyReportSummary

mcp = FastMCP("reporting")


def _aggregate_window(
    session: Session, client_id: int, start_dt: date, end_dt: date
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute overall KPIs and per-campaign summaries for a date window."""
    rows = session.execute(
        select(Campaign, DailyMetric)
        .join(DailyMetric, DailyMetric.campaign_id == Campaign.id)
        .where(
            Campaign.client_id == client_id,
            DailyMetric.date >= start_dt,
            DailyMetric.date <= end_dt,
        )
    ).all()

    by_camp: dict[int, dict[str, Any]] = {}
    tot_imp = tot_clicks = tot_conv = 0
    tot_spend = tot_rev = 0.0

    for camp, dm in rows:
        tot_imp += dm.impressions
        tot_clicks += dm.clicks
        tot_spend += dm.spend
        tot_conv += dm.conversions
        tot_rev += dm.revenue

        entry = by_camp.setdefault(
            camp.id,
            {
                "campaign_id": camp.id,
                "campaign_name": camp.name,
                "channel": camp.channel,
                "impressions": 0,
                "clicks": 0,
                "spend": 0.0,
                "conversions": 0,
                "revenue": 0.0,
            },
        )
        entry["impressions"] += dm.impressions
        entry["clicks"] += dm.clicks
        entry["spend"] += dm.spend
        entry["conversions"] += dm.conversions
        entry["revenue"] += dm.revenue

    derived = compute_derived_metrics(tot_imp, tot_clicks, tot_spend, tot_conv, tot_rev)
    kpis: dict[str, Any] = {
        "impressions": tot_imp,
        "clicks": tot_clicks,
        "spend": round(tot_spend, 2),
        "conversions": tot_conv,
        "revenue": round(tot_rev, 2),
        "ctr": derived.ctr,
        "cpa": derived.cpa,
        "roas": derived.roas,
    }

    camp_list: list[dict[str, Any]] = []
    for item in by_camp.values():
        d = compute_derived_metrics(
            item["impressions"],
            item["clicks"],
            item["spend"],
            item["conversions"],
            item["revenue"],
        )
        camp_list.append(
            {
                "campaign_id": item["campaign_id"],
                "campaign_name": item["campaign_name"],
                "channel": item["channel"],
                "spend": round(item["spend"], 2),
                "conversions": item["conversions"],
                "revenue": round(item["revenue"], 2),
                "cpa": d.cpa,
                "roas": d.roas,
            }
        )
    return kpis, camp_list


def _pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None:
        return None
    ratio = safe_divide(current - previous, previous)
    return round(ratio * 100.0, 2) if ratio is not None else None


def build_weekly_report_payload(
    session: Session,
    client_id: int,
    week_start: date,
    store: FaissStore | None = None,
) -> WeeklyReportSummary:
    """Build deterministic weekly KPIs, WoW deltas, top/bottom campaigns, and anomalies."""
    client = session.get(Client, client_id)
    if client is None:
        raise ValueError(f"Client {client_id} does not exist.")

    week_end = week_start + timedelta(days=6)
    prev_start = week_start - timedelta(days=7)
    prev_end = week_start - timedelta(days=1)

    curr_kpis, camp_list = _aggregate_window(session, client_id, week_start, week_end)
    prev_kpis, _ = _aggregate_window(session, client_id, prev_start, prev_end)

    curr_kpis["wow_spend_pct"] = _pct_change(curr_kpis["spend"], prev_kpis["spend"])
    curr_kpis["wow_conversions_pct"] = _pct_change(
        float(curr_kpis["conversions"]), float(prev_kpis["conversions"])
    )
    curr_kpis["wow_cpa_pct"] = _pct_change(curr_kpis["cpa"], prev_kpis["cpa"])
    curr_kpis["wow_roas_pct"] = _pct_change(curr_kpis["roas"], prev_kpis["roas"])

    ranked = sorted(
        camp_list,
        key=lambda c: (c["roas"] if c["roas"] is not None else -1.0, c["conversions"]),
        reverse=True,
    )
    top_campaigns = ranked[:3]
    bottom_campaigns = list(reversed(ranked[-3:])) if ranked else []

    anomalies = detect_anomalies_data(session, client_id=client_id)

    pending_rows = session.execute(
        select(ProposedAction, Campaign.name)
        .join(Campaign, Campaign.id == ProposedAction.campaign_id)
        .where(Campaign.client_id == client_id, ProposedAction.status == "pending")
        .order_by(ProposedAction.id.desc())
    ).all()
    pending_actions = [
        {
            "action_id": act.id,
            "campaign_id": act.campaign_id,
            "campaign_name": camp_name,
            "action_type": act.action_type,
            "params": act.params,
            "rationale": act.rationale,
            "confidence": act.confidence,
        }
        for act, camp_name in pending_rows
    ]

    raw_insights = search_past_insights_data(
        query=f"{client.name} weekly performance budget anomalies",
        client_id=client_id,
        top_k=3,
        store=store,
        session=session,
    )
    related_insights = [InsightMatch.model_validate(item) for item in raw_insights]

    return WeeklyReportSummary(
        client_id=client.id,
        client_name=client.name,
        period_start=week_start,
        period_end=week_end,
        kpis=curr_kpis,
        top_campaigns=top_campaigns,
        bottom_campaigns=bottom_campaigns,
        anomalies=anomalies,
        pending_actions=pending_actions,
        related_insights=related_insights,
    )


def save_report_record(
    session: Session,
    client_id: int,
    period_start: date,
    period_end: date,
    markdown_body: str,
    delivered_via: str = "outbox",
    store: FaissStore | None = None,
) -> Report:
    """Persist a generated weekly report and record a concise summary insight."""
    report = Report(
        client_id=client_id,
        period_start=period_start,
        period_end=period_end,
        markdown_body=markdown_body,
        delivered_via=delivered_via,
    )
    session.add(report)
    session.flush()

    first_line = next(
        (line.strip("# ") for line in markdown_body.splitlines() if line.strip()),
        "Generated weekly report.",
    )
    record_report_insight(session, report, first_line, store=store)
    return report


def deliver_report(
    session: Session,
    client_id: int,
    report_id: int,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Post a saved report to Slack if configured, otherwise write to local outbox/."""
    cfg = settings or get_settings()
    report = session.get(Report, report_id)
    client = session.get(Client, client_id)
    if report is None or client is None or report.client_id != client_id:
        raise ValueError(f"Report {report_id} for client {client_id} not found.")

    if cfg.slack_webhook_url.strip():
        resp = httpx.post(
            cfg.slack_webhook_url.strip(),
            json={"text": report.markdown_body[:3800]},
            timeout=10.0,
        )
        resp.raise_for_status()
        report.delivered_via = "slack"
        session.flush()
        return {"report_id": report.id, "delivered_via": "slack", "destination": "slack_webhook"}

    slug = re.sub(r"[^a-z0-9]+", "_", client.name.lower()).strip("_")
    outbox = Path(cfg.outbox_dir)
    outbox.mkdir(parents=True, exist_ok=True)
    target_file = outbox / f"{slug}_{report.period_start.isoformat()}.md"
    target_file.write_text(report.markdown_body, encoding="utf-8")
    report.delivered_via = "outbox"
    session.flush()
    return {"report_id": report.id, "delivered_via": "outbox", "destination": str(target_file)}


@mcp.tool()
def build_weekly_report_data(client_id: int, week_start: str) -> dict[str, Any]:
    """Aggregate KPIs, WoW deltas, top/bottom campaigns, anomalies, and pending actions."""
    start_dt = date.fromisoformat(week_start)
    with session_scope() as session:
        return build_weekly_report_payload(session, client_id, start_dt).model_dump(mode="json")


@mcp.tool()
def save_report(
    client_id: int,
    period_start: str,
    period_end: str,
    markdown_body: str,
) -> dict[str, Any]:
    """Save a generated Markdown weekly report to PostgreSQL and return its `report_id`."""
    with session_scope() as session:
        report = save_report_record(
            session=session,
            client_id=client_id,
            period_start=date.fromisoformat(period_start),
            period_end=date.fromisoformat(period_end),
            markdown_body=markdown_body,
        )
        return {"report_id": report.id, "client_id": client_id}


@mcp.tool()
def post_report(client_id: int, report_id: int) -> dict[str, Any]:
    """Deliver a saved weekly report to Slack (or local `outbox/` if webhook is empty)."""
    with session_scope() as session:
        return deliver_report(session, client_id=client_id, report_id=report_id)


if __name__ == "__main__":
    mcp.run(transport="stdio")
