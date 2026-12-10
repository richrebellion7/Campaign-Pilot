"""
Deterministic weekly report aggregation queries backing `reporting_server`.

Role in the system : Computes weekly KPIs, WoW% changes, top/bottom campaigns, anomalies,
                     pending actions, and related insights for one client.
Read this after    : backend/app/mcp_servers/ads_data_queries.py
Key functions      : build_weekly_report_payload
Design notes       : Split out of reporting_server.py so aggregation logic and FastMCP
                     tool/delivery wrappers each remain concise (<200 lines).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.metrics import compute_derived_metrics, safe_divide
from app.db.models import Campaign, Client, DailyMetric, ProposedAction
from app.mcp_servers.anomaly_detector import detect_anomalies_data
from app.mcp_servers.memory_server import search_past_insights_data
from app.memory.faiss_store import FaissStore
from app.schemas.tool_models import InsightMatch, WeeklyReportSummary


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
