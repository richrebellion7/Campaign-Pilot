"""
Structured output contracts for CampaignPilot LangGraph agents.

Role in the system : Defines AgentAnswer and Recommendation validated at agent finalize steps.
Read this after    : backend/app/schemas/tool_models.py
Key functions      : AgentAnswer, Recommendation, Evidence
Design notes       : `key_figures` feeds deterministic eval scoring; `caveats` captures
                     data-quality issues and suspected prompt-injection attempts.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    """Single piece of metric or memory evidence backing a recommendation."""

    metric: str
    value: float | str
    period: str
    insight_id: int | None = None


class Recommendation(BaseModel):
    """Validated budget or status recommendation produced by the Recommender agent."""

    action_type: Literal["increase_budget", "decrease_budget", "pause_campaign", "shift_budget"]
    campaign_id: int
    change_pct: float | None = None
    to_campaign_id: int | None = None
    rationale: str
    evidence: list[Evidence] = Field(min_length=1)
    expected_impact: str
    confidence: Literal["low", "medium", "high"]


class AgentAnswer(BaseModel):
    """Canonical structured response returned by every CampaignPilot agent."""

    answer_text: str
    key_figures: dict[str, float] = Field(default_factory=dict)
    referenced_campaign_ids: list[int] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    proposed_action_ids: list[int] = Field(default_factory=list)
