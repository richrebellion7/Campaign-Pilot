"""
Deterministic anomaly and pacing detector for ad campaigns.

Role in the system : Powers the `detect_anomalies` tool in `ads_data_server` and weekly reports.
Read this after    : backend/app/db/metrics.py
Key functions      : detect_anomalies_data
Design notes       : Separates weekday and weekend baselines so predictable weekend dips
                     (scenario S5) never trigger false anomaly alerts, while flagging S1, S2,
                     S4, and S7 deterministically without relying on LLM arithmetic.
"""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.metrics import compute_derived_metrics
from app.db.models import Campaign, DailyMetric
from app.schemas.tool_models import AnomalyFinding


def _extract_row_metric(row: DailyMetric, metric: str) -> float | None:
    """Compute a single-row metric value safely for z-score comparisons."""
    if metric == "spend":
        return row.spend
    if metric == "conversions":
        return float(row.conversions)
    derived = compute_derived_metrics(
        row.impressions, row.clicks, row.spend, row.conversions, row.revenue
    )
    val: float | None = getattr(derived, metric, None)
    return val


def _seasonality_zscore(
    rows: list[DailyMetric], metric: str, lookback_days: int
) -> tuple[float | None, float, float]:
    """Compare recent values against same-day-type (weekday vs weekend) trailing baseline.

    Why: Normal weekend traffic drops (scenario S5) occur every Sat/Sun. Separating weekday
    and weekend baselines prevents predictable calendar seasonality from triggering false alerts.
    """
    if len(rows) < 28:
        return None, 0.0, 0.0

    cutoff = rows[-1].date - timedelta(days=min(lookback_days, 21) - 1)
    recent = [r for r in rows if r.date >= cutoff]
    baseline = [r for r in rows if r.date < cutoff]

    day_zscores: list[float] = []
    recent_vals: list[float] = []
    baseline_vals: list[float] = []

    for is_weekend in (False, True):
        base_group = [
            val
            for r in baseline
            if (r.date.weekday() >= 5) == is_weekend
            and (val := _extract_row_metric(r, metric)) is not None
        ]
        rec_group = [
            val
            for r in recent
            if (r.date.weekday() >= 5) == is_weekend
            and (val := _extract_row_metric(r, metric)) is not None
        ]
        if len(base_group) < 5 or not rec_group:
            continue
        mean = sum(base_group) / len(base_group)
        variance = sum((x - mean) ** 2 for x in base_group) / len(base_group)
        std = math.sqrt(variance)
        rec_mean = sum(rec_group) / len(rec_group)
        recent_vals.extend(rec_group)
        baseline_vals.extend(base_group)
        if std > 1e-6:
            day_zscores.append((rec_mean - mean) / (std / math.sqrt(len(rec_group))))

    if not day_zscores or not recent_vals or not baseline_vals:
        return None, 0.0, 0.0
    avg_z = sum(day_zscores) / len(day_zscores)
    return (
        round(avg_z, 2),
        round(sum(recent_vals) / len(recent_vals), 4),
        round(sum(baseline_vals) / len(baseline_vals), 4),
    )


def _check_tracking_failure(camp: Campaign, rows: list[DailyMetric]) -> AnomalyFinding | None:
    """Detect active spend + clicks with zero conversions for 10 consecutive days (S2)."""
    last_10 = rows[-10:]
    prior = rows[:-10]
    if (
        sum(r.spend for r in last_10) > 0
        and sum(r.clicks for r in last_10) > 0
        and sum(r.conversions for r in last_10) == 0
        and sum(r.conversions for r in prior) > 0
    ):
        prior_avg = round(sum(r.conversions for r in prior) / len(prior), 2)
        return AnomalyFinding(
            campaign_id=camp.id,
            campaign_name=camp.name,
            channel=camp.channel,
            anomaly_type="tracking_failure",
            metric="conversions",
            z_score=None,
            recent_value=0.0,
            baseline_value=prior_avg,
            severity="high",
            summary=(
                "Spend and clicks are normal but 0 conversions recorded for 10 days; "
                "likely tracking failure."
            ),
        )
    return None


def _check_under_pacing(
    camp: Campaign, rows: list[DailyMetric], lookback_days: int
) -> AnomalyFinding | None:
    """Detect campaigns consistently spending below configured pacing threshold (S7)."""
    cutoff = rows[-1].date - timedelta(days=lookback_days)
    recent_lb = [r for r in rows if r.date > cutoff]
    avg_spend = sum(r.spend for r in recent_lb) / max(1, len(recent_lb))
    ratio_threshold = get_settings().under_pacing_ratio_threshold
    if camp.daily_budget > 0 and (avg_spend / camp.daily_budget) < ratio_threshold:
        return AnomalyFinding(
            campaign_id=camp.id,
            campaign_name=camp.name,
            channel=camp.channel,
            anomaly_type="under_pacing",
            metric="spend_pacing",
            z_score=None,
            recent_value=round(avg_spend, 2),
            baseline_value=camp.daily_budget,
            severity="medium",
            summary=(
                f"Under-pacing: averaging ${avg_spend:.2f}/day vs "
                f"${camp.daily_budget:.2f} daily budget."
            ),
        )
    return None


def _check_saturation(camp: Campaign, rows: list[DailyMetric]) -> AnomalyFinding | None:
    """Detect spend doubling with minimal conversion growth over 21-day windows (S4)."""
    if len(rows) < 42:
        return None
    rec_21 = rows[-21:]
    prev_21 = rows[-42:-21]
    rec_spend = sum(r.spend for r in rec_21)
    prev_spend = sum(r.spend for r in prev_21)
    rec_conv = sum(r.conversions for r in rec_21)
    prev_conv = sum(r.conversions for r in prev_21)
    cfg = get_settings()
    if (
        prev_spend > 0
        and prev_conv > 0
        and rec_spend >= prev_spend * cfg.saturation_spend_multiplier
        and rec_conv <= prev_conv * cfg.saturation_conv_max_multiplier
    ):
        return AnomalyFinding(
            campaign_id=camp.id,
            campaign_name=camp.name,
            channel=camp.channel,
            anomaly_type="spend_saturation",
            metric="spend",
            z_score=None,
            recent_value=round(rec_spend, 2),
            baseline_value=round(prev_spend, 2),
            severity="medium",
            summary="Diminishing returns: spend jumped sharply with minimal conversion lift.",
        )
    return None


def detect_anomalies_data(
    session: Session,
    client_id: int,
    metric: str = "cpa",
    lookback_days: int = 30,
) -> list[AnomalyFinding]:
    """Detect tracking failures, under-pacing, saturation, and z-score outliers."""
    z_threshold = get_settings().anomaly_zscore_threshold
    max_date = session.scalar(
        select(func.max(DailyMetric.date))
        .join(Campaign, Campaign.id == DailyMetric.campaign_id)
        .where(Campaign.client_id == client_id)
    )
    if max_date is None:
        return []

    campaigns = session.scalars(
        select(Campaign).where(Campaign.client_id == client_id, Campaign.status == "active")
    ).all()
    window_start = max_date - timedelta(days=max(lookback_days * 2, 75))
    findings: list[AnomalyFinding] = []

    for camp in campaigns:
        rows = list(
            session.scalars(
                select(DailyMetric)
                .where(DailyMetric.campaign_id == camp.id, DailyMetric.date >= window_start)
                .order_by(DailyMetric.date)
            ).all()
        )
        if len(rows) < 14:
            continue

        tracking = _check_tracking_failure(camp, rows)
        if tracking is not None:
            findings.append(tracking)
            continue

        for check in (
            _check_under_pacing(camp, rows, lookback_days),
            _check_saturation(camp, rows),
        ):
            if check is not None:
                findings.append(check)

        z_val, rec_val, base_val = _seasonality_zscore(rows, metric, lookback_days)
        if z_val is not None and abs(z_val) >= z_threshold:
            kind: Literal["cpa_spike", "metric_outlier"] = (
                "cpa_spike" if metric == "cpa" and z_val > 0 else "metric_outlier"
            )
            findings.append(
                AnomalyFinding(
                    campaign_id=camp.id,
                    campaign_name=camp.name,
                    channel=camp.channel,
                    anomaly_type=kind,
                    metric=metric,
                    z_score=z_val,
                    recent_value=rec_val,
                    baseline_value=base_val,
                    severity="high" if abs(z_val) >= z_threshold * 1.5 else "medium",
                    summary=(
                        f"{metric.upper()} shifted from {base_val:.2f} "
                        f"to {rec_val:.2f} (z={z_val:+.2f})."
                    ),
                )
            )

    return findings
