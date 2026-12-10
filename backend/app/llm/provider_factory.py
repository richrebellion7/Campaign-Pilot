"""
Factory and runtime state for selecting the active LLM provider.

Role in the system : Instantiates GroqProvider or OllamaProvider from config or overrides.
Read this after    : backend/app/llm/groq_provider.py, backend/app/llm/ollama_provider.py
Key functions      : create_llm_provider, get_active_provider_config, set_active_provider
Design notes       : Stores an in-memory runtime override so the Settings API endpoint can
                     switch providers without restarting FastAPI, while evals pass explicit flags.
"""

from typing import Literal

from app.config import Settings, get_settings
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.groq_provider import GroqProvider
from app.llm.ollama_provider import OllamaProvider

ProviderName = Literal["groq", "ollama"]

_runtime_provider_override: ProviderName | None = None
_runtime_model_override: str | None = None


def set_active_provider(
    provider: ProviderName,
    model: str | None = None,
) -> tuple[ProviderName, str]:
    """Update the active runtime LLM provider and optional model override."""
    global _runtime_provider_override, _runtime_model_override
    if provider not in ("groq", "ollama"):
        raise LLMProviderError(f"Unsupported LLM provider: {provider}")
    _runtime_provider_override = provider
    _runtime_model_override = model.strip() if model else None
    return get_active_provider_config()


def reset_active_provider_override() -> None:
    """Clear runtime provider overrides back to Settings defaults (used in tests)."""
    global _runtime_provider_override, _runtime_model_override
    _runtime_provider_override = None
    _runtime_model_override = None


def get_active_provider_config(settings: Settings | None = None) -> tuple[ProviderName, str]:
    """Return the active `(provider_name, model_name)` considering runtime overrides."""
    cfg = settings or get_settings()
    provider: ProviderName = _runtime_provider_override or cfg.llm_provider
    if _runtime_model_override:
        return provider, _runtime_model_override
    model = cfg.groq_model if provider == "groq" else cfg.ollama_model
    return provider, model


def create_llm_provider(
    provider: ProviderName | None = None,
    model: str | None = None,
    settings: Settings | None = None,
) -> LLMProvider:
    """Build the configured LLMProvider instance from explicit args, override, or Settings."""
    cfg = settings or get_settings()
    active_provider, default_model = get_active_provider_config(cfg)
    chosen_provider = provider or active_provider
    chosen_model = model or (
        cfg.groq_model
        if chosen_provider == "groq"
        else cfg.ollama_model
        if provider is not None
        else default_model
    )

    if chosen_provider == "groq":
        return GroqProvider(
            api_key=cfg.groq_api_key,
            model_name=chosen_model,
            timeout_seconds=float(cfg.agent_timeout_seconds),
        )
    if chosen_provider == "ollama":
        return OllamaProvider(
            base_url=cfg.ollama_base_url,
            model_name=chosen_model,
            timeout_seconds=float(cfg.agent_timeout_seconds),
        )
    raise LLMProviderError(f"Unsupported LLM provider: {chosen_provider}")
