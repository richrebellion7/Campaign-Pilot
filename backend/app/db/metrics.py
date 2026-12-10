"""
Deterministic derived-metric calculations for ad campaign performance.

Role in the system : Single shared implementation of CTR, CPC, conversion rate, CPA, and ROAS.
Read this after    : backend/app/db/models.py
Key functions      : safe_divide, compute_derived_metrics
Design notes       : Keeps all metric math in Python/SQL rather than LLM reasoning; returns None
                     on zero denominators so callers and views never crash on division by zero.
"""

from dataclasses import dataclass


def safe_divide(numerator: float, denominator: float) -> float | None:
    """Divide numerator by denominator, returning None when denominator is zero or negative."""
    if denominator <= 0:
        return None
    return numerator / denominator


@dataclass(frozen=True)
class DerivedMetrics:
    """Computed campaign efficiency ratios rounded for stable presentation."""

    ctr: float | None
    cpc: float | None
    conversion_rate: float | None
    cpa: float | None
    roas: float | None


def compute_derived_metrics(
    impressions: int,
    clicks: int,
    spend: float,
    conversions: int,
    revenue: float,
) -> DerivedMetrics:
    """Compute CTR, CPC, conversion rate, CPA, and ROAS with zero-safe division.

    Why: Matches the exact formulas in `views.sql` (`v_daily_metrics`) so Python services,
    MCP tools, and SQL queries produce identical numbers.
    """
    raw_ctr = safe_divide(float(clicks), float(impressions))
    raw_cpc = safe_divide(float(spend), float(clicks))
    raw_cvr = safe_divide(float(conversions), float(clicks))
    raw_cpa = safe_divide(float(spend), float(conversions))
    raw_roas = safe_divide(float(revenue), float(spend))

    return DerivedMetrics(
        ctr=round(raw_ctr, 6) if raw_ctr is not None else None,
        cpc=round(raw_cpc, 4) if raw_cpc is not None else None,
        conversion_rate=round(raw_cvr, 6) if raw_cvr is not None else None,
        cpa=round(raw_cpa, 4) if raw_cpa is not None else None,
        roas=round(raw_roas, 4) if raw_roas is not None else None,
    )
