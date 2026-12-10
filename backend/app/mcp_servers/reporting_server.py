"""
FastMCP stdio server for weekly report data aggregation, persistence, and delivery (`reporting`).

Role in the system : Gives the Reporter agent and report_service deterministic report data,
                     report persistence, and Slack/outbox delivery tools.
Read this after    : backend/app/mcp_servers/reporting_queries.py
Key functions      : save_report_record, deliver_report, build_weekly_report_data,
                     save_report, post_report
Design notes       : Delivers to Slack webhook when configured, otherwise writes Markdown files
                     to `Settings.outbox_dir`.
                     Runnable standalone via `python -m app.mcp_servers.reporting_server`.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Client, Report
from app.db.session import session_scope
from app.mcp_servers.reporting_queries import build_weekly_report_payload
from app.memory.faiss_store import FaissStore
from app.memory.insight_writer import record_report_insight

mcp = FastMCP("reporting")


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
