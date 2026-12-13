"""
Deterministic synthetic data generator for CampaignPilot.

Role in the system : Populates clients, campaigns, 120 days of daily_metrics, and seed insights,
                     and records planted anomalies (S1-S7) in evals/dataset/ground_truth.json.
Read this after    : backend/scripts/synthetic_catalog.py
Key functions      : seed_database, generate_daily_row, main
Design notes       : Uses fixed seed 42 so `make seed` and eval reference queries stay identical
                     across runs. Kept concise by isolating static specs in synthetic_catalog.py.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.models import (  # noqa: E402
    ActionAuditLog,
    AgentRun,
    Campaign,
    Client,
    DailyMetric,
    Insight,
    ProposedAction,
    Report,
)
from app.db.session import session_scope  # noqa: E402
from scripts.synthetic_catalog import (  # noqa: E402
    CAMPAIGN_SPECS,
    CHANNEL_BASELINES,
    CLIENTS_SPEC,
    SCENARIO_DESCRIPTIONS,
    SEED_INSIGHTS,
    CampaignSpec,
)

RANDOM_SEED = 42
HISTORY_DAYS = 120


def _apply_scenario_factors(
    spec: CampaignSpec,
    days_from_end: int,
    base_spend: float,
    base_cvr: float,
    base_aov: float,
) -> tuple[float, float, float]:
    """Adjust daily spend, conversion rate, and order value for planted scenarios S1-S7."""
    spend, cvr, aov = base_spend, base_cvr, base_aov

    if spec.scenario_id == "S1" and days_from_end < 21:
        cvr = base_cvr / 3.0
    elif spec.scenario_id == "S2" and days_from_end < 10:
        return spend, 0.0, 0.0
    elif spec.scenario_id == "S3":
        spend = spec.daily_budget * 0.99
        cvr = base_cvr * 1.5
        aov = base_aov * 1.35
    elif spec.scenario_id == "S4":
        if days_from_end < 21:
            spend = spec.daily_budget * 1.85
            cvr = base_cvr * 0.55
        else:
            spend = spec.daily_budget * 0.925
    elif spec.scenario_id == "S7" and days_from_end < 30:
        spend = spec.daily_budget * 0.50

    return spend, cvr, aov


def generate_daily_row(
    spec: CampaignSpec,
    day: date,
    days_from_end: int,
    rng: random.Random,
) -> dict[str, Any]:
    """Generate one deterministic DailyMetric payload for a campaign and date."""
    baseline = CHANNEL_BASELINES[spec.channel]
    # Normal weekend dip (~30% lower volume on Sat/Sun) present across all campaigns (S5).
    weekend_factor = 0.70 if day.weekday() >= 5 else 1.0
    noise = rng.uniform(0.92, 1.08)

    base_spend = spec.daily_budget * 0.92 * weekend_factor * noise
    spend, cvr, aov = _apply_scenario_factors(
        spec,
        days_from_end,
        base_spend,
        baseline.cvr * rng.uniform(0.92, 1.08),
        baseline.aov * rng.uniform(0.95, 1.05),
    )
    if spec.scenario_id == "S3":
        spend *= weekend_factor

    clicks = max(1, round(spend / (baseline.cpc * rng.uniform(0.93, 1.07))))
    impressions = max(clicks, round(clicks / (baseline.ctr * rng.uniform(0.92, 1.08))))

    if spec.scenario_id == "S2" and days_from_end < 10:
        conversions = 0
        revenue = 0.0
    else:
        conversions = max(0, round(clicks * cvr))
        revenue = round(conversions * aov, 2)

    return {
        "date": day,
        "impressions": impressions,
        "clicks": clicks,
        "spend": round(spend, 2),
        "conversions": conversions,
        "revenue": revenue,
    }


def _seed_insights(
    session: Session,
    clients: list[Client],
    campaigns: list[Campaign],
) -> list[dict[str, Any]]:
    """Insert 10 historical seed insights so memory retrieval has grounded context."""
    by_name = {c.name: c for c in campaigns}
    seeded: list[dict[str, Any]] = []
    for client_idx, camp_name, channel, text in SEED_INSIGHTS:
        camp = by_name.get(camp_name) if camp_name else None
        insight = Insight(
            client_id=clients[client_idx].id,
            campaign_id=camp.id if camp else None,
            channel=channel,
            text=text,
            source="seed",
        )
        session.add(insight)
        session.flush()
        seeded.append({"id": insight.id, "client_id": insight.client_id, "text": text})
    return seeded


def _build_ground_truth(
    end_date: date,
    campaigns: list[Campaign],
    seeded_insights: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble ground_truth.json mapping S1-S7 scenarios to exact campaign IDs and dates."""
    scenarios: dict[str, Any] = {}
    for spec, camp in zip(CAMPAIGN_SPECS, campaigns, strict=True):
        if spec.scenario_id:
            scenarios[spec.scenario_id] = {
                "campaign_id": camp.id,
                "campaign_name": camp.name,
                "client_id": camp.client_id,
                "channel": camp.channel,
                "diagnosis": SCENARIO_DESCRIPTIONS[spec.scenario_id],
            }
    return {
        "seed": RANDOM_SEED,
        "end_date": end_date.isoformat(),
        "start_date": (end_date - timedelta(days=HISTORY_DAYS - 1)).isoformat(),
        "total_clients": len(CLIENTS_SPEC),
        "total_campaigns": len(campaigns),
        "total_days": HISTORY_DAYS,
        "total_metric_rows": len(campaigns) * HISTORY_DAYS,
        "scenarios": scenarios,
        "seeded_insights": seeded_insights,
    }


def seed_database(
    session: Session,
    end_date: date | None = None,
    ground_truth_path: Path | None = None,
) -> dict[str, Any]:
    """Reset and populate deterministic synthetic data, returning ground truth metadata."""
    rng = random.Random(RANDOM_SEED)
    anchor_end = end_date or (date.today() - timedelta(days=1))

    for model in (
        ActionAuditLog,
        ProposedAction,
        Insight,
        Report,
        DailyMetric,
        Campaign,
        AgentRun,
        Client,
    ):
        session.execute(delete(model))
    session.flush()

    clients = [Client(name=name, industry=industry) for name, industry in CLIENTS_SPEC]
    session.add_all(clients)
    session.flush()

    campaigns = [
        Campaign(
            client_id=clients[spec.client_idx].id,
            channel=spec.channel,
            name=spec.name,
            objective=spec.objective,
            daily_budget=spec.daily_budget,
            status="active",
            notes=spec.notes,
        )
        for spec in CAMPAIGN_SPECS
    ]
    session.add_all(campaigns)
    session.flush()

    metric_objects: list[DailyMetric] = []
    for spec, camp in zip(CAMPAIGN_SPECS, campaigns, strict=True):
        for offset in range(HISTORY_DAYS):
            days_from_end = HISTORY_DAYS - 1 - offset
            day = anchor_end - timedelta(days=days_from_end)
            row = generate_daily_row(spec, day, days_from_end, rng)
            metric_objects.append(DailyMetric(campaign_id=camp.id, **row))
    session.add_all(metric_objects)

    seeded_insights = _seed_insights(session, clients, campaigns)
    ground_truth = _build_ground_truth(anchor_end, campaigns, seeded_insights)

    if ground_truth_path is not None:
        ground_truth_path.parent.mkdir(parents=True, exist_ok=True)
        ground_truth_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")

    return ground_truth


def main() -> None:
    """CLI entrypoint for seeding the configured database and writing ground_truth.json."""
    parser = argparse.ArgumentParser(description="Seed deterministic CampaignPilot data.")
    parser.add_argument("--end-date", type=date.fromisoformat, default=None)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    gt_path = repo_root / "evals" / "dataset" / "ground_truth.json"

    with session_scope() as session:
        gt = seed_database(session, end_date=args.end_date, ground_truth_path=gt_path)
    print(f"Seeded {gt['total_campaigns']} campaigns and {gt['total_metric_rows']} metric rows.")


if __name__ == "__main__":
    main()
