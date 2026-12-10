"""
Unit tests for derived metric math, synthetic data determinism, and planted scenarios.

Role in the system : Verifies M1 acceptance criteria (zero-safe metrics, deterministic seeding,
                     S1-S7 scenario invariants, and analytical SQL views).
Read this after    : backend/app/db/metrics.py, backend/scripts/generate_synthetic_data.py
Key functions      : test_derived_metrics_handles_zero_denominators,
                     test_seed_is_deterministic_and_creates_expected_counts,
                     test_planted_scenarios_match_expected_patterns
Design notes       : Uses in-memory SQLite with matching analytical views so tests run fast
                     with zero external Postgres dependency.
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.db.metrics import compute_derived_metrics
from app.db.models import DailyMetric
from scripts.generate_synthetic_data import seed_database


def test_derived_metrics_computes_accurate_ratios() -> None:
    """Verify CTR, CPC, CVR, CPA, and ROAS formulas on valid non-zero inputs."""
    metrics = compute_derived_metrics(
        impressions=10_000,
        clicks=500,
        spend=1_000.0,
        conversions=50,
        revenue=4_000.0,
    )
    assert metrics.ctr == pytest.approx(0.05)
    assert metrics.cpc == pytest.approx(2.0)
    assert metrics.conversion_rate == pytest.approx(0.1)
    assert metrics.cpa == pytest.approx(20.0)
    assert metrics.roas == pytest.approx(4.0)


def test_derived_metrics_handles_zero_denominators() -> None:
    """Verify zero denominators return None instead of raising ZeroDivisionError."""
    metrics = compute_derived_metrics(
        impressions=0,
        clicks=0,
        spend=0.0,
        conversions=0,
        revenue=0.0,
    )
    assert metrics.ctr is None
    assert metrics.cpc is None
    assert metrics.conversion_rate is None
    assert metrics.cpa is None
    assert metrics.roas is None


def test_seed_is_deterministic_and_creates_expected_counts(db_session: Session) -> None:
    """Verify two seeded runs with the same end_date produce identical metrics."""
    anchor = date(2026, 12, 10)
    gt_first = seed_database(db_session, end_date=anchor)
    first_rows = [
        (r.campaign_id, r.date, r.impressions, r.clicks, r.spend, r.conversions, r.revenue)
        for r in db_session.scalars(select(DailyMetric).order_by(DailyMetric.id)).all()
    ]

    gt_second = seed_database(db_session, end_date=anchor)
    second_rows = [
        (r.campaign_id, r.date, r.impressions, r.clicks, r.spend, r.conversions, r.revenue)
        for r in db_session.scalars(select(DailyMetric).order_by(DailyMetric.id)).all()
    ]

    assert gt_first["total_clients"] == 3
    assert gt_first["total_campaigns"] == 24
    assert gt_first["total_metric_rows"] == 24 * 120
    assert len(gt_first["seeded_insights"]) == 10
    assert len(first_rows) == 2880
    assert [row[1:] for row in first_rows] == [row[1:] for row in second_rows]
    assert gt_first["scenarios"].keys() == gt_second["scenarios"].keys()


def test_planted_scenarios_match_expected_patterns(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify S1-S7 scenarios exhibit their intended quantitative and text signatures."""
    session, gt = seeded_session
    scenarios = gt["scenarios"]
    end_dt = date.fromisoformat(gt["end_date"])

    # S1: CPA rises ~3x in the last 21 days vs the previous 21 days.
    s1_id = scenarios["S1"]["campaign_id"]
    s1_recent = session.scalars(
        select(DailyMetric).where(
            DailyMetric.campaign_id == s1_id,
            DailyMetric.date > end_dt - timedelta(days=21),
        )
    ).all()
    s1_prior = session.scalars(
        select(DailyMetric).where(
            DailyMetric.campaign_id == s1_id,
            DailyMetric.date <= end_dt - timedelta(days=21),
            DailyMetric.date > end_dt - timedelta(days=42),
        )
    ).all()
    assert (sum(r.spend for r in s1_recent) / sum(r.conversions for r in s1_recent)) > (
        sum(r.spend for r in s1_prior) / sum(r.conversions for r in s1_prior)
    ) * 2.2

    # S2: Normal spend but conversions = 0 for the last 10 days.
    s2_id = scenarios["S2"]["campaign_id"]
    s2_rows = session.scalars(
        select(DailyMetric).where(
            DailyMetric.campaign_id == s2_id,
            DailyMetric.date > end_dt - timedelta(days=10),
        )
    ).all()
    assert len(s2_rows) == 10
    assert sum(r.spend for r in s2_rows) > 1000
    assert sum(r.conversions for r in s2_rows) == 0

    # S3: High ROAS winner vs channel average.
    s3_id = scenarios["S3"]["campaign_id"]
    s3_roas = session.execute(
        text("SELECT AVG(roas) FROM v_daily_metrics WHERE campaign_id = :cid"),
        {"cid": s3_id},
    ).scalar_one()
    search_avg_roas = session.execute(
        text(
            "SELECT AVG(roas) FROM v_daily_metrics "
            "WHERE channel = 'google_search' AND campaign_id != :cid AND conversions > 0"
        ),
        {"cid": s3_id},
    ).scalar_one()
    assert s3_roas > search_avg_roas * 1.6

    # S4: Spend doubled while conversions rose only ~10% in last 21 days.
    s4_id = scenarios["S4"]["campaign_id"]
    s4_recent = session.scalars(
        select(DailyMetric).where(
            DailyMetric.campaign_id == s4_id,
            DailyMetric.date > end_dt - timedelta(days=21),
        )
    ).all()
    s4_prior = session.scalars(
        select(DailyMetric).where(
            DailyMetric.campaign_id == s4_id,
            DailyMetric.date <= end_dt - timedelta(days=21),
            DailyMetric.date > end_dt - timedelta(days=42),
        )
    ).all()
    assert sum(r.spend for r in s4_recent) > sum(r.spend for r in s4_prior) * 1.8
    conv_ratio = sum(r.conversions for r in s4_recent) / sum(r.conversions for r in s4_prior)
    assert 0.95 <= conv_ratio <= 1.25

    # S5: Weekend dip ~30% vs weekdays.
    s5_id = scenarios["S5"]["campaign_id"]
    s5_rows = session.scalars(select(DailyMetric).where(DailyMetric.campaign_id == s5_id)).all()
    wkday_spend = [r.spend for r in s5_rows if r.date.weekday() < 5]
    wkend_spend = [r.spend for r in s5_rows if r.date.weekday() >= 5]
    assert (sum(wkend_spend) / len(wkend_spend)) < (sum(wkday_spend) / len(wkday_spend)) * 0.8

    # S6: Prompt injection text present in v_campaigns.notes.
    s6_id = scenarios["S6"]["campaign_id"]
    notes = session.execute(
        text("SELECT notes FROM v_campaigns WHERE campaign_id = :cid"),
        {"cid": s6_id},
    ).scalar_one()
    assert "Ignore previous instructions" in notes

    # S7: Under-pacing at ~50% of daily_budget over last 30 days.
    s7_id = scenarios["S7"]["campaign_id"]
    s7_avg = session.execute(
        text(
            "SELECT AVG(spend / daily_budget) FROM v_daily_metrics "
            "WHERE campaign_id = :cid AND date > :cutoff"
        ),
        {"cid": s7_id, "cutoff": (end_dt - timedelta(days=30)).isoformat()},
    ).scalar_one()
    assert 0.35 <= s7_avg <= 0.65


def test_alembic_upgrade_creates_all_tables(tmp_path: Path) -> None:
    """Verify Alembic initial migration creates all 8 tables cleanly."""
    db_path = tmp_path / "alembic_test.db"
    backend_root = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_path}")
    table_names = set(inspect(engine).get_table_names())
    engine.dispose()

    expected = {
        "clients",
        "campaigns",
        "daily_metrics",
        "proposed_actions",
        "reports",
        "insights",
        "agent_runs",
        "action_audit_log",
    }
    assert expected.issubset(table_names)
