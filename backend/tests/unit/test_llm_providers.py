"""
Unit tests for LLM providers, factory switching, health checks, and token pricing.

Role in the system : Verifies M2 acceptance criteria without requiring live API keys or Ollama.
Read this after    : backend/app/llm/provider_factory.py
Key functions      : test_factory_switches_between_groq_and_ollama,
                     test_ollama_unreachable_returns_clear_error,
                     test_estimate_cost_usd_for_groq_and_ollama
Design notes       : Uses httpx.MockTransport / monkeypatch so offline and error paths execute
                     deterministically in milliseconds.
"""

from collections.abc import Generator

import httpx
import pytest
from langchain_core.messages import AIMessage
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama

from app.config import Settings
from app.llm.base import LLMProviderError, extract_token_usage
from app.llm.groq_provider import GroqProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.provider_factory import (
    create_llm_provider,
    get_active_provider_config,
    reset_active_provider_override,
    set_active_provider,
)
from app.llm.token_pricing import estimate_cost_usd


@pytest.fixture(autouse=True)
def _clean_provider_override() -> Generator[None, None, None]:
    """Ensure runtime provider override never leaks across tests."""
    reset_active_provider_override()
    yield
    reset_active_provider_override()


def test_factory_builds_groq_and_ollama_providers() -> None:
    """Verify factory selects and builds the requested provider chat model."""
    settings = Settings(groq_api_key="gsk_test_key_123", llm_provider="groq")
    groq_provider = create_llm_provider(settings=settings)
    assert isinstance(groq_provider, GroqProvider)
    assert isinstance(groq_provider.get_chat_model(), ChatGroq)

    ollama_provider = create_llm_provider(provider="ollama", settings=settings)
    assert isinstance(ollama_provider, OllamaProvider)
    assert isinstance(ollama_provider.get_chat_model(), ChatOllama)


def test_runtime_provider_switching_overrides_default() -> None:
    """Verify set_active_provider changes the default returned by get_active_provider_config."""
    settings = Settings(llm_provider="groq", groq_model="llama-3.3-70b-versatile")
    assert get_active_provider_config(settings) == ("groq", "llama-3.3-70b-versatile")

    set_active_provider("ollama", model="qwen3:8b")
    assert get_active_provider_config(settings) == ("ollama", "qwen3:8b")


def test_groq_missing_key_raises_clear_error() -> None:
    """Verify GroqProvider raises LLMProviderError when GROQ_API_KEY is empty."""
    provider = GroqProvider(api_key="", model_name="llama-3.3-70b-versatile")
    healthy, msg = provider.check_health()
    assert not healthy
    assert "missing" in msg.lower()
    with pytest.raises(LLMProviderError, match="GROQ_API_KEY"):
        provider.get_chat_model()


def test_ollama_unreachable_degrades_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify unreachable Ollama returns (False, reason) quickly instead of hanging."""

    def _raise_connect_error(*_args: object, **_kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "get", _raise_connect_error)
    provider = OllamaProvider(base_url="http://localhost:11434", model_name="llama3.1:8b")
    healthy, msg = provider.check_health()
    assert not healthy
    assert "unreachable" in msg.lower()


def test_estimate_cost_usd_for_groq_and_ollama() -> None:
    """Verify Ollama costs $0.00 and Groq cost uses configured per-million token prices."""
    settings = Settings(groq_input_price_per_m=0.59, groq_output_price_per_m=0.79)
    assert estimate_cost_usd("ollama", 10_000, 2_000, settings=settings) == 0.0
    cost = estimate_cost_usd("groq", 1_000_000, 1_000_000, settings=settings)
    assert cost == pytest.approx(1.38)


def test_extract_token_usage_supports_langchain_metadata() -> None:
    """Verify token extraction handles both usage_metadata and response_metadata."""
    msg_usage = AIMessage(
        content="hi",
        usage_metadata={"input_tokens": 120, "output_tokens": 45, "total_tokens": 165},
    )
    usage = extract_token_usage(msg_usage)
    assert usage.prompt_tokens == 120
    assert usage.completion_tokens == 45

    msg_ollama = AIMessage(
        content="hi",
        response_metadata={"prompt_eval_count": 80, "eval_count": 30},
    )
    usage_ollama = extract_token_usage(msg_ollama)
    assert usage_ollama.prompt_tokens == 80
    assert usage_ollama.completion_tokens == 30
