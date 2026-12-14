"""
Centralized application settings loaded from environment variables and `.env`.

Role in the system : Single source of truth for configuration, limits, and model defaults.
Read this after    : .env.example
Key functions      : Settings, get_settings
Design notes       : Uses pydantic-settings so every threshold (no magic numbers) is typed and
                     overridable via environment variables; caches a singleton via lru_cache.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for CampaignPilot backend services and agents."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- Section: Database connections ----
    database_url: str = Field(
        default="postgresql+psycopg://campaignpilot:campaignpilot@localhost:5432/campaignpilot",
        description="Read/write connection string used by API, migrations, and services.",
    )
    readonly_database_url: str = Field(
        default="postgresql+psycopg://readonly_agent:readonly_agent@localhost:5432/campaignpilot",
        description="Read-only DB role connection string used only by the SQL MCP tool.",
    )

    # ---- Section: LLM providers and pricing ----
    llm_provider: Literal["groq", "ollama"] = Field(
        default="groq",
        description="Active LLM backend provider.",
    )
    groq_api_key: str = Field(default="", description="Groq API key.")
    groq_model: str = Field(
        default="openai/gpt-oss-120b",
        description="Groq chat model supporting native tool calling.",
    )
    groq_input_price_per_m: float = Field(
        default=0.33,
        description="Groq input token price in USD per 1M tokens.",
    )
    groq_output_price_per_m: float = Field(
        default=0.71,
        description="Groq output token price in USD per 1M tokens.",
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for local Ollama daemon.",
    )
    ollama_model: str = Field(
        default="llama3.1:8b",
        description="Ollama chat model supporting native tool calling.",
    )

    # ---- Section: Vector memory ----
    embedding_backend: Literal["local", "hash"] = Field(
        default="local",
        description="Embedding backend (`local` sentence-transformers or lightweight `hash`).",
    )
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Local embedding model used for FAISS vector memory.",
    )
    faiss_index_dir: Path = Field(
        default=Path("./data/faiss"),
        description="Directory where the FAISS index and ID mapping are saved.",
    )

    # ---- Section: Weekly reporting & scheduler ----
    slack_webhook_url: str = Field(
        default="",
        description="Optional Slack Incoming Webhook URL; empty writes to local outbox.",
    )
    outbox_dir: Path = Field(
        default=Path("./outbox"),
        description="Directory for local markdown reports when Slack is not configured.",
    )
    report_cron: str = Field(
        default="0 9 * * MON",
        description="Cron schedule (min hour day month dow) for weekly client reports.",
    )
    timezone: str = Field(
        default="Asia/Kolkata",
        description="IANA timezone for scheduled jobs.",
    )

    # ---- Section: Guardrails & limits (no magic numbers in business logic) ----
    agent_max_steps: int = Field(
        default=8,
        ge=1,
        le=30,
        description="Maximum tool-calling steps permitted in one agent run.",
    )
    agent_timeout_seconds: int = Field(
        default=60,
        ge=5,
        le=300,
        description="Wall-clock timeout in seconds for a single agent run.",
    )
    agent_max_tokens: int = Field(
        default=24000,
        ge=500,
        description="Per-run token cap (prompt + completion) before halting.",
    )
    max_budget_change_pct: float = Field(
        default=30.0,
        gt=0.0,
        le=100.0,
        description="Maximum absolute percentage budget change an agent may propose.",
    )
    sql_row_limit: int = Field(
        default=500,
        ge=1,
        le=5000,
        description="Maximum rows returned by run_readonly_sql.",
    )
    sql_timeout_ms: int = Field(
        default=5000,
        ge=100,
        le=60000,
        description="PostgreSQL statement_timeout in milliseconds for agent SQL queries.",
    )
    anomaly_zscore_threshold: float = Field(
        default=2.0,
        gt=0.0,
        description="Z-score threshold used by deterministic anomaly detection.",
    )
    under_pacing_ratio_threshold: float = Field(
        default=0.65,
        gt=0.0,
        lt=1.0,
        description="Flag under-pacing when avg daily spend falls below this fraction of budget.",
    )
    saturation_spend_multiplier: float = Field(
        default=1.6,
        gt=1.0,
        description="Flag saturation when recent 21d spend grows by at least this multiplier.",
    )
    saturation_conv_max_multiplier: float = Field(
        default=1.25,
        gt=1.0,
        description="Flag saturation only when conversions grow by at most this multiplier.",
    )
    max_request_bytes: int = Field(
        default=2_097_152,
        ge=1024,
        description="Maximum HTTP request payload size in bytes (default 2 MiB).",
    )
    lazy_mcp_warmup: bool = Field(
        default=False,
        description="Defer spawning MCP stdio servers until first tool use (low-RAM hosts).",
    )

    # ---- Section: API security ----
    api_key: str = Field(
        default="",
        description="Optional API key checked via X-API-Key header when non-empty.",
    )
    cors_origins: str = Field(
        default="http://localhost:3001,http://127.0.0.1:3001",
        description="Comma-separated list of allowed CORS origins.",
    )
    cors_origin_regex: str = Field(
        default=r"https://.*\.vercel\.app",
        description="Optional regex matching allowed frontend preview/production origins.",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application Settings instance."""
    return Settings()
