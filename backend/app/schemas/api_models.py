"""
Pydantic v2 request and response schemas for the CampaignPilot FastAPI endpoints.

Role in the system : Validates HTTP payloads and standardizes `{error: {code, message}}` replies.
Read this after    : backend/app/schemas/agent_models.py
Key functions      : ChatRequest, ActionDecisionRequest, ProviderSwitchRequest, CsvUploadResponse
Design notes       : Keeps HTTP contracts separate from internal ORM models.
"""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Structured error body returned by all API exception handlers."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Standard error envelope `{ "error": { "code", "message" } }`."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Liveness and dependency reachability payload."""

    status: Literal["ok", "degraded"]
    database: bool
    database_detail: str
    llm_provider: str
    llm_reachable: bool
    llm_detail: str


class ChatRequest(BaseModel):
    """Request body for `POST /api/chat` SSE endpoint."""

    question: str = Field(min_length=1, max_length=4000)
    client_id: int | None = None


class ActionDecisionRequest(BaseModel):
    """Optional note submitted when approving or rejecting a proposed action."""

    note: str | None = Field(default=None, max_length=1000)


class ActionResponse(BaseModel):
    """Serialized ProposedAction returned by `/api/actions`."""

    id: int
    run_id: int | None
    campaign_id: int
    campaign_name: str | None = None
    action_type: str
    params: dict[str, Any]
    rationale: str
    evidence: list[dict[str, Any]]
    confidence: str
    status: str
    decided_at: datetime | None = None
    decision_note: str | None = None
    applied_at: datetime | None = None
    created_at: datetime


class ReportGenerateRequest(BaseModel):
    """Optional scope for manual report generation via `POST /api/reports/generate`."""

    client_id: int | None = None
    week_start: date | None = None
    force: bool = False


class ReportResponse(BaseModel):
    """Serialized weekly report metadata and markdown body."""

    id: int
    client_id: int
    client_name: str | None = None
    period_start: date
    period_end: date
    markdown_body: str
    delivered_via: str
    created_at: datetime


class RunResponse(BaseModel):
    """Full execution trace of one AgentRun."""

    id: int
    question: str
    intent: str
    provider: str
    model: str
    status: str
    steps: list[dict[str, Any]]
    final_answer: dict[str, Any] | None = None
    prompt_tokens: int
    completion_tokens: int
    est_cost_usd: float
    latency_ms: int
    error: str | None = None
    created_at: datetime


class ProviderSwitchRequest(BaseModel):
    """Request body for `PUT /api/settings/llm-provider`."""

    provider: Literal["groq", "ollama"]
    model: str | None = None


class SettingsResponse(BaseModel):
    """Current non-secret backend settings visible to the Settings UI."""

    llm_provider: str
    active_model: str
    groq_model: str
    ollama_model: str
    ollama_base_url: str
    agent_max_steps: int
    agent_timeout_seconds: int
    max_budget_change_pct: float
    report_cron: str
    timezone: str


class CsvRowError(BaseModel):
    """Validation error for a single CSV row during import."""

    row_number: int
    error: str


class CsvUploadResponse(BaseModel):
    """Summary of a CSV campaign metrics import."""

    client_id: int
    rows_processed: int
    rows_upserted: int
    campaigns_created: list[str]
    errors: list[CsvRowError]
