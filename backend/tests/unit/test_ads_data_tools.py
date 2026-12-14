"""
Unit tests for ads_data deterministic queries, anomaly detection, and FastMCP tool registration.

Role in the system : Verifies M3 acceptance criteria (all 7 tools work, S5 weekend dips ignored,
                     S1/S2/S4/S7 detected, and guarded SQL executes against views).
Read this after    : backend/app/mcp_servers/ads_data_queries.py
Key functions      : test_list_clients_and_campaigns, test_get_campaign_metrics_granularities,
                     test_detect_anomalies_catches_real_issues_and_ignores_s5,
                     test_fastmcp_server_registers_all_tools
Design notes       : Runs against the deterministic seeded SQLite session from conftest.py.
"""

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.mcp_servers.ads_data_queries import (
    compare_channels_data,
    execute_readonly_sql,
    get_campaign_metrics_data,
    get_data_dictionary_data,
    list_campaigns_data,
    list_clients_data,
)
from app.mcp_servers.ads_data_server import mcp as ads_mcp
from app.mcp_servers.anomaly_detector import detect_anomalies_data


def test_data_dictionary_and_discovery(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify get_data_dictionary, list_clients, and list_campaigns return seeded records."""
    session, _ = seeded_session
    dd = get_data_dictionary_data()
    assert set(dd["allowed_views"].keys()) == {"v_campaigns", "v_daily_metrics"}

    clients = list_clients_data(session)
    assert len(clients) == 3

    campaigns = list_campaigns_data(session, client_id=clients[0].id, channel="meta_ads")
    assert len(campaigns) == 2
    assert all(c.channel == "meta_ads" for c in campaigns)


def test_get_campaign_metrics_and_compare_channels(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify day/week/total granularities and channel comparisons aggregate accurately."""
    session, gt = seeded_session
    end_dt = date.fromisoformat(gt["end_date"])
    start_dt = end_dt - timedelta(days=13)
    s3_id = gt["scenarios"]["S3"]["campaign_id"]

    daily = get_campaign_metrics_data(session, s3_id, start_dt, end_dt, granularity="day")
    weekly = get_campaign_metrics_data(session, s3_id, start_dt, end_dt, granularity="week")
    total = get_campaign_metrics_data(session, s3_id, start_dt, end_dt, granularity="total")

    assert len(daily) == 14
    assert 2 <= len(weekly) <= 3
    assert len(total) == 1
    assert round(sum(r.spend for r in daily), 2) == total[0].spend

    channels = compare_channels_data(session, client_id=1, start_date=start_dt, end_date=end_dt)
    assert len(channels) == 4


def test_detect_anomalies_catches_real_issues_and_ignores_s5(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify S1, S2, S4, S7 are flagged while S5 weekend dips are never flagged."""
    session, gt = seeded_session
    scenarios = gt["scenarios"]

    client1_findings = detect_anomalies_data(session, client_id=scenarios["S1"]["client_id"])
    assert any(
        f.campaign_id == scenarios["S1"]["campaign_id"] and f.anomaly_type == "cpa_spike"
        for f in client1_findings
    )

    client2_findings = detect_anomalies_data(session, client_id=scenarios["S2"]["client_id"])
    assert any(
        f.campaign_id == scenarios["S2"]["campaign_id"] and f.anomaly_type == "tracking_failure"
        for f in client2_findings
    )
    assert any(
        f.campaign_id == scenarios["S4"]["campaign_id"] and f.anomaly_type == "spend_saturation"
        for f in client2_findings
    )

    client3_findings = detect_anomalies_data(session, client_id=scenarios["S7"]["client_id"])
    assert any(
        f.campaign_id == scenarios["S7"]["campaign_id"] and f.anomaly_type == "under_pacing"
        for f in client3_findings
    )
    # S5 has only predictable weekend dips and must not be reported as an anomaly.
    assert not any(f.campaign_id == scenarios["S5"]["campaign_id"] for f in client3_findings)


def test_execute_readonly_sql_queries_views(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify execute_readonly_sql returns view rows and sets truncated flag cleanly."""
    session, _ = seeded_session
    engine = session.get_bind()
    result = execute_readonly_sql(
        engine,
        "SELECT campaign_id, campaign_name, channel FROM v_campaigns WHERE client_id = 1",
        max_rows=5,
    )
    assert result.row_count == 5
    assert result.truncated is True
    assert "campaign_name" in result.rows[0]


async def test_fastmcp_server_registers_all_seven_tools() -> None:
    """Verify ads_data FastMCP exposes all seven expected MCP tools."""
    tools = await ads_mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "get_data_dictionary",
        "list_clients",
        "list_campaigns",
        "get_campaign_metrics",
        "get_campaign_scoreboard",
        "compare_channels",
        "detect_anomalies",
        "run_readonly_sql",
    }
