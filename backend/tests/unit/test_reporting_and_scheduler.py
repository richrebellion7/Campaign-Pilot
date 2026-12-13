"""
Unit tests for weekly reporting, outbox/Slack delivery, idempotency, and APScheduler.

Role in the system : Verifies M7 reporting and scheduler acceptance criteria.
Read this after    : backend/app/services/report_service.py,
                     backend/app/services/weekly_report_scheduler.py
Key functions      : test_weekly_report_generates_outbox_and_is_idempotent,
                     test_weekly_report_delivers_to_slack_when_configured,
                     test_scheduler_parses_cron_and_runs_all_clients
Design notes       : Uses in-memory SQLite, HashingEmbedder, and tmp_path outbox.
"""

from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.orm import Session

from app.config import Settings
from app.mcp_servers.reporting_server import mcp as reporting_mcp
from app.memory.embedder import HashingEmbedder
from app.memory.faiss_store import FaissStore
from app.services.report_service import generate_weekly_report_for_client
from app.services.weekly_report_scheduler import (
    create_weekly_scheduler,
    run_weekly_reports_for_all_clients,
)


async def test_reporting_server_registers_expected_tools() -> None:
    """Verify reporting FastMCP registers build_weekly_report_data, save_report, post_report."""
    tools = await reporting_mcp.list_tools()
    assert {t.name for t in tools} == {
        "build_weekly_report_data",
        "save_report",
        "post_report",
    }


def test_weekly_report_generates_outbox_and_is_idempotent(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify report includes all sections, writes outbox markdown, and skips duplicates."""
    session, _ = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)
    settings = Settings(outbox_dir=tmp_path / "outbox", slack_webhook_url="")

    report1, created1, delivery1 = generate_weekly_report_for_client(
        session,
        client_id=1,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
    )
    assert created1 is True
    assert delivery1["delivered_via"] == "outbox"
    out_file = Path(delivery1["destination"])
    assert out_file.exists()
    body = out_file.read_text(encoding="utf-8")
    assert "## Headline KPIs & Week-over-Week Change" in body
    assert "## Top 3 Campaigns" in body
    assert "## Anomalies Detected" in body
    assert "## Recommended Actions (Pending Human Approval)" in body
    assert "## Notes from Past Insights" in body

    # Second run for the same client & week must be idempotent.
    report2, created2, delivery2 = generate_weekly_report_for_client(
        session,
        client_id=1,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
    )
    assert created2 is False
    assert report2.id == report1.id
    assert delivery2["skipped"] is True

    # Force refresh updates the existing report in place without duplicating.
    report3, created3, delivery3 = generate_weekly_report_for_client(
        session,
        client_id=1,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
        force=True,
    )
    assert created3 is False
    assert report3.id == report1.id
    assert delivery3["refreshed"] is True


def test_weekly_report_delivers_to_slack_when_configured(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Slack webhook receives POST when SLACK_WEBHOOK_URL is set."""
    session, _ = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)
    posted: list[str] = []

    def _fake_post(url: str, **_kwargs: Any) -> httpx.Response:
        posted.append(url)
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", _fake_post)
    settings = Settings(
        outbox_dir=tmp_path / "outbox",
        slack_webhook_url="https://hooks.slack.com/services/T00/B00/XXX",
    )
    report, created, delivery = generate_weekly_report_for_client(
        session,
        client_id=2,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
    )
    assert created is True
    assert report.delivered_via == "slack"
    assert delivery["delivered_via"] == "slack"
    assert posted == ["https://hooks.slack.com/services/T00/B00/XXX"]


def test_scheduler_parses_cron_and_runs_all_clients(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify weekly job generates one report per client and configures APScheduler."""
    session, _ = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)
    settings = Settings(
        outbox_dir=tmp_path / "outbox",
        slack_webhook_url="",
        report_cron="0 9 * * MON",
        timezone="Asia/Kolkata",
    )

    scheduler = create_weekly_scheduler(settings=settings)
    jobs = scheduler.get_jobs()
    assert len(jobs) == 1
    assert jobs[0].id == "weekly_client_reports"

    first_run = run_weekly_reports_for_all_clients(
        session=session,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
    )
    assert len(first_run) == 3
    assert all(item["created"] is True for item in first_run)

    second_run = run_weekly_reports_for_all_clients(
        session=session,
        week_start=date(2026, 12, 4),
        store=store,
        settings=settings,
    )
    assert all(item["created"] is False for item in second_run)
