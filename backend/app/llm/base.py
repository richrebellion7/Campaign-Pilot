"""
Abstract base interface and token-usage helpers for LLM providers.

Role in the system : Contract implemented by GroqProvider and OllamaProvider.
Read this after    : backend/app/llm/README.md
Key functions      : LLMProvider, TokenUsage, LLMProviderError, extract_token_usage
Design notes       : Wraps LangChain BaseChatModel so agents remain provider-agnostic while
                     supporting health checks and normalized token accounting.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider is misconfigured or unreachable."""


@dataclass(frozen=True)
class TokenUsage:
    """Normalized token counts extracted from one model response."""

    prompt_tokens: int = 0
    completion_tokens: int = 0


def extract_token_usage(message: AIMessage) -> TokenUsage:
    """Extract prompt and completion token counts from a LangChain AIMessage.

    Why: Different providers store usage in `usage_metadata` or `response_metadata`.
    Checking both keeps token accounting consistent across Groq, Ollama, and fakes.
    """
    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict):
        return TokenUsage(
            prompt_tokens=int(usage.get("input_tokens", 0) or 0),
            completion_tokens=int(usage.get("output_tokens", 0) or 0),
        )

    meta = getattr(message, "response_metadata", None) or {}
    token_usage = meta.get("token_usage") or {}
    if isinstance(token_usage, dict) and token_usage:
        return TokenUsage(
            prompt_tokens=int(token_usage.get("prompt_tokens", 0) or 0),
            completion_tokens=int(token_usage.get("completion_tokens", 0) or 0),
        )

    return TokenUsage(
        prompt_tokens=int(meta.get("prompt_eval_count", 0) or 0),
        completion_tokens=int(meta.get("eval_count", 0) or 0),
    )


class LLMProvider(ABC):
    """Common interface for switchable chat-model providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    def get_chat_model(self, temperature: float = 0.0) -> BaseChatModel:
        """Return a LangChain BaseChatModel configured for tool calling."""

    @abstractmethod
    def check_health(self) -> tuple[bool, str]:
        """Check whether the provider is reachable and configured."""
