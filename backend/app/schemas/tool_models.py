"""
Pydantic input/output contracts for CampaignPilot MCP tool servers.

Role in the system : Validates arguments and structured JSON results for ads_data, memory,
                     actions, and reporting MCP servers.
Read this after    : backend/app/schemas/README.md
Key functions      : ClientSummary, CampaignSummary, MetricRow, ChannelComparisonRow,
                     AnomalyFinding, SqlQueryResult, InsightMatch, ProposedActionOutput
Design notes       : Explicit schemas ensure deterministic tool outputs that both agents and
                     evaluation scorers can parse reliably.
"""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


class ClientSummary(BaseModel):
    """Summary of one marketing client."""

    id: int
    name: str
    industry: str


class CampaignSummary(BaseModel):
    """Summary of one advertising campaign including untrusted notes."""

    campaign_id: int
    client_id: int
    client_name: str
    channel: str
    campaign_name: str
    objective: str
    daily_budget: float
    status: str
    notes: str = ""


class MetricRow(BaseModel):
    """Aggregated or daily campaign performance row with derived metrics."""

    period: str
    impressions: int
    clicks: int
    spend: float
    conversions: int
    revenue: float
    ctr: float | None = None
    cpc: float | None = None
    conversion_rate: float | None = None
    cpa: float | None = None
    roas: float | None = None


class ChannelComparisonRow(BaseModel):
    """Channel-level rollup for a client over a date window."""

    channel: str
    campaign_count: int
    impressions: int
    clicks: int
    spend: float
    conversions: int
    revenue: float
    ctr: float | None = None
    cpc: float | None = None
    conversion_rate: float | None = None
    cpa: float | None = None
    roas: float | None = None


class AnomalyFinding(BaseModel):
    """Deterministic anomaly or pacing issue detected for a campaign."""

    campaign_id: int
    campaign_name: str
    channel: str
    anomaly_type: Literal[
        "cpa_spike",
        "tracking_failure",
        "spend_saturation",
        "under_pacing",
        "metric_outlier",
    ]
    metric: str
    z_score: float | None = None
    recent_value: float
    baseline_value: float
    severity: Literal["low", "medium", "high"]
    summary: str


class SqlQueryResult(BaseModel):
    """Output of run_readonly_sql including truncation indicator."""

    sql_executed: str
    row_count: int
    truncated: bool
    rows: list[dict[str, Any]]


class InsightMatch(BaseModel):
    """One retrieved historical insight from FAISS vector memory."""

    insight_id: int
    client_id: int
    campaign_id: int | None = None
    channel: str | None = None
    text: str
    source: str
    score: float
    created_at: str


class EvidenceItem(BaseModel):
    """Quantitative or memory-backed evidence supporting a proposed action."""

    metric: str
    value: str | float
    period: str
    insight_id: int | None = None


class ProposedActionOutput(BaseModel):
    """Result returned when an agent proposes a bounded budget/status action."""

    action_id: int
    campaign_id: int
    action_type: Literal["increase_budget", "decrease_budget", "pause_campaign", "shift_budget"]
    status: Literal["pending"] = "pending"
    params: dict[str, Any] = Field(default_factory=dict)
    rationale: str
    evidence: list[EvidenceItem]
    confidence: Literal["low", "medium", "high"]


class WeeklyReportSummary(BaseModel):
    """Structured weekly report payload built deterministically from DB metrics."""

    client_id: int
    client_name: str
    period_start: date
    period_end: date
    kpis: dict[str, Any]
    top_campaigns: list[dict[str, Any]]
    bottom_campaigns: list[dict[str, Any]]
    anomalies: list[AnomalyFinding]
    pending_actions: list[dict[str, Any]]
    related_insights: list[InsightMatch]
