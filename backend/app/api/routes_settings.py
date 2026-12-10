"""
API routes for inspecting configuration and switching active LLM provider at runtime.

Role in the system : Powers the `/settings` UI page (GET /api/settings, PUT llm-provider).
Read this after    : backend/app/llm/provider_factory.py
Key functions      : get_settings_info, switch_llm_provider
Design notes       : Never exposes secret fields such as `groq_api_key` or `api_key`.
"""

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.llm.base import LLMProviderError
from app.llm.provider_factory import get_active_provider_config, set_active_provider
from app.schemas.api_models import ProviderSwitchRequest, SettingsResponse

router = APIRouter(tags=["settings"])


def _build_settings_response() -> SettingsResponse:
    cfg = get_settings()
    provider, active_model = get_active_provider_config(cfg)
    return SettingsResponse(
        llm_provider=provider,
        active_model=active_model,
        groq_model=cfg.groq_model,
        ollama_model=cfg.ollama_model,
        ollama_base_url=cfg.ollama_base_url,
        agent_max_steps=cfg.agent_max_steps,
        agent_timeout_seconds=cfg.agent_timeout_seconds,
        max_budget_change_pct=cfg.max_budget_change_pct,
        report_cron=cfg.report_cron,
        timezone=cfg.timezone,
    )


@router.get("/settings", response_model=SettingsResponse)
def get_settings_info() -> SettingsResponse:
    """Return active LLM provider and non-secret guardrail configuration."""
    return _build_settings_response()


@router.put("/settings/llm-provider", response_model=SettingsResponse)
def switch_llm_provider(body: ProviderSwitchRequest) -> SettingsResponse:
    """Switch the active LLM backend between `groq` and `ollama` at runtime."""
    try:
        set_active_provider(body.provider, model=body.model)
    except LLMProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _build_settings_response()
