"""
Token-based cost estimation for Groq and Ollama LLM runs.

Role in the system : Computes estimated USD cost from prompt and completion token counts.
Read this after    : backend/app/config.py
Key functions      : estimate_cost_usd
Design notes       : Prices come from Settings (never hard-coded in business logic) so model
                     pricing updates require only `.env` changes; Ollama always costs $0.00.
"""

from app.config import Settings, get_settings


def estimate_cost_usd(
    provider: str,
    prompt_tokens: int,
    completion_tokens: int,
    settings: Settings | None = None,
) -> float:
    """Estimate USD cost for a run from token counts and configured per-million rates."""
    if provider == "ollama":
        return 0.0

    cfg = settings or get_settings()
    input_cost = (max(0, prompt_tokens) / 1_000_000) * cfg.groq_input_price_per_m
    output_cost = (max(0, completion_tokens) / 1_000_000) * cfg.groq_output_price_per_m
    return round(input_cost + output_cost, 6)
