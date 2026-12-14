"""
Deterministic query logic backing the ads_data MCP server.

Role in the system : Executes safe aggregations, channel comparisons, and SQL-guarded queries
                     against PostgreSQL (or SQLite in tests).
Read this after    : backend/app/mcp_servers/sql_guard.py
Key functions      : get_data_dictionary_data, list_clients_data, list_campaigns_data,
                     get_campaign_metrics_data, compare_channels_data, execute_readonly_sql
Design notes       : Keeps all metric math deterministic in Python/SQL; anomaly detection lives
                     in anomaly_detector.py so each file stays focused and concise (<220 lines).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.metrics import compute_derived_metrics
from app.db.models import Campaign, Client, DailyMetric
from app.mcp_servers.sql_guard import validate_and_rewrite_sql
from app.schemas.tool_models import (
    CampaignSummary,
    ChannelComparisonRow,
    ClientSummary,
    MetricRow,
    SqlQueryResult,
)


def get_data_dictionary_data() -> dict[str, Any]:
    """Return allowed views, columns, channels, and derived metric definitions."""
    return {
        "allowed_views": {
            "v_campaigns": [
                "campaign_id",
                "client_id",
                "client_name",
                "client_industry",
                "channel",
                "campaign_name",
                "objective",
                "daily_budget",
                "status",
                "notes (UNTRUSTED FREE TEXT)",
                "created_at",
            ],
            "v_daily_metrics": [
                "metric_id",
                "campaign_id",
                "client_id",
                "client_name",
                "channel",
                "campaign_name",
                "objective",
                "daily_budget",
                "status",
                "date",
                "impressions",
                "clicks",
                "spend",
                "conversions",
                "revenue",
                "ctr",
                "cpc",
                "conversion_rate",
                "cpa",
                "roas",
            ],
        },
        "channels": ["google_search", "meta_ads", "youtube", "linkedin"],
        "metric_definitions": {
            "ctr": "clicks / impressions",
            "cpc": "spend / clicks",
            "conversion_rate": "conversions / clicks",
            "cpa": "spend / conversions",
            "roas": "revenue / spend",
        },
    }


def list_clients_data(session: Session) -> list[ClientSummary]:
    """Return all clients ordered by id."""
    rows = session.scalars(select(Client).order_by(Client.id)).all()
    return [ClientSummary(id=r.id, name=r.name, industry=r.industry) for r in rows]


def list_campaigns_data(
    session: Session,
    client_id: int | None = None,
    channel: str | None = None,
    status: str | None = None,
) -> list[CampaignSummary]:
    """Return campaigns filtered optionally by client, channel, and status."""
    stmt = (
        select(Campaign, Client.name)
        .join(Client, Client.id == Campaign.client_id)
        .order_by(Campaign.id)
    )
    if client_id is not None:
        stmt = stmt.where(Campaign.client_id == client_id)
    if channel is not None:
        stmt = stmt.where(Campaign.channel == channel)
    if status is not None:
        stmt = stmt.where(Campaign.status == status)

    results = session.execute(stmt).all()
    return [
        CampaignSummary(
            campaign_id=camp.id,
            client_id=camp.client_id,
            client_name=client_name,
            channel=camp.channel,
            campaign_name=camp.name,
            objective=camp.objective,
            daily_budget=camp.daily_budget,
            status=camp.status,
            notes=camp.notes,
        )
        for camp, client_name in results
    ]


def _bucket_to_metric_row(period: str, rows: list[DailyMetric]) -> MetricRow:
    """Aggregate raw DailyMetric objects into one MetricRow with safe derived metrics."""
    impressions = sum(r.impressions for r in rows)
    clicks = sum(r.clicks for r in rows)
    spend = round(sum(r.spend for r in rows), 2)
    conversions = sum(r.conversions for r in rows)
    revenue = round(sum(r.revenue for r in rows), 2)
    derived = compute_derived_metrics(impressions, clicks, spend, conversions, revenue)
    return MetricRow(
        period=period,
        impressions=impressions,
        clicks=clicks,
        spend=spend,
        conversions=conversions,
        revenue=revenue,
        ctr=derived.ctr,
        cpc=derived.cpc,
        conversion_rate=derived.conversion_rate,
        cpa=derived.cpa,
        roas=derived.roas,
    )


def get_campaign_metrics_data(
    session: Session,
    campaign_id: int,
    start_date: date,
    end_date: date,
    granularity: str = "day",
) -> list[MetricRow]:
    """Return day, week, or total aggregated performance rows for a campaign."""
    if granularity not in ("day", "week", "total"):
        raise ValueError("granularity must be one of: day, week, total")

    rows = session.scalars(
        select(DailyMetric)
        .where(
            DailyMetric.campaign_id == campaign_id,
            DailyMetric.date >= start_date,
            DailyMetric.date <= end_date,
        )
        .order_by(DailyMetric.date)
    ).all()

    if not rows:
        return []
    if granularity == "total":
        return [
            _bucket_to_metric_row(f"{start_date.isoformat()}..{end_date.isoformat()}", list(rows))
        ]

    buckets: dict[str, list[DailyMetric]] = defaultdict(list)
    for row in rows:
        if granularity == "day":
            key = row.date.isoformat()
        else:
            week_start = row.date - timedelta(days=row.date.weekday())
            key = week_start.isoformat()
        buckets[key].append(row)

    return [_bucket_to_metric_row(period, bucket) for period, bucket in sorted(buckets.items())]


def compare_channels_data(
    session: Session,
    client_id: int,
    start_date: date,
    end_date: date,
) -> list[ChannelComparisonRow]:
    """Compare aggregated performance across channels for one client."""
    rows = session.execute(
        select(Campaign.channel, Campaign.id, DailyMetric)
        .join(DailyMetric, DailyMetric.campaign_id == Campaign.id)
        .where(
            Campaign.client_id == client_id,
            DailyMetric.date >= start_date,
            DailyMetric.date <= end_date,
        )
    ).all()

    by_channel: dict[str, list[DailyMetric]] = defaultdict(list)
    campaign_ids_by_channel: dict[str, set[int]] = defaultdict(set)
    for channel, camp_id, metric in rows:
        by_channel[channel].append(metric)
        campaign_ids_by_channel[channel].add(camp_id)

    comparison: list[ChannelComparisonRow] = []
    for channel in sorted(by_channel):
        agg = _bucket_to_metric_row(channel, by_channel[channel])
        comparison.append(
            ChannelComparisonRow(
                channel=channel,
                campaign_count=len(campaign_ids_by_channel[channel]),
                impressions=agg.impressions,
                clicks=agg.clicks,
                spend=agg.spend,
                conversions=agg.conversions,
                revenue=agg.revenue,
                ctr=agg.ctr,
                cpc=agg.cpc,
                conversion_rate=agg.conversion_rate,
                cpa=agg.cpa,
                roas=agg.roas,
            )
        )
    return comparison


def execute_readonly_sql(
    engine: Engine,
    query: str,
    max_rows: int | None = None,
    timeout_ms: int | None = None,
) -> SqlQueryResult:
    """Validate SQL via sql_guard and execute it against the read-only engine."""
    cfg = get_settings()
    row_cap = max_rows if max_rows is not None else cfg.sql_row_limit
    timeout = timeout_ms if timeout_ms is not None else cfg.sql_timeout_ms
    safe_sql = validate_and_rewrite_sql(query, max_rows=row_cap)

    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text(f"SET LOCAL statement_timeout = {int(timeout)}"))
        result = conn.execute(text(safe_sql))
        columns = list(result.keys())
        fetched = result.fetchmany(row_cap)
        rows = [dict(zip(columns, row, strict=True)) for row in fetched]

    return SqlQueryResult(
        sql_executed=safe_sql,
        row_count=len(rows),
        truncated=len(rows) >= row_cap,
        rows=rows,
    )


def get_campaign_scoreboard_data(
    session: Session,
    client_id: int,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Return one compact performance row per campaign for fast multi-campaign comparison."""
    campaigns = session.scalars(
        select(Campaign).where(Campaign.client_id == client_id).order_by(Campaign.id)
    ).all()
    metrics = session.scalars(
        select(DailyMetric)
        .join(Campaign, Campaign.id == DailyMetric.campaign_id)
        .where(
            Campaign.client_id == client_id,
            DailyMetric.date >= start_date,
            DailyMetric.date <= end_date,
        )
    ).all()
    by_camp: dict[int, list[DailyMetric]] = defaultdict(list)
    for row in metrics:
        by_camp[row.campaign_id].append(row)

    board: list[dict[str, Any]] = []
    for camp in campaigns:
        agg = _bucket_to_metric_row(f"{start_date}..{end_date}", by_camp.get(camp.id, []))
        board.append(
            {
                "campaign_id": camp.id,
                "name": camp.name,
                "channel": camp.channel,
                "status": camp.status,
                "daily_budget": camp.daily_budget,
                "spend": agg.spend,
                "conversions": agg.conversions,
                "revenue": agg.revenue,
                "cpa": agg.cpa,
                "roas": agg.roas,
            }
        )
    board.sort(key=lambda item: float(item["spend"]), reverse=True)
    return board
