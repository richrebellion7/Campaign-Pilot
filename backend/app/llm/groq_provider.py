"""
Groq cloud LLM provider implementation using langchain-groq.

Role in the system : Supplies fast cloud tool-calling chat models behind LLMProvider.
Read this after    : backend/app/llm/base.py
Key functions      : GroqProvider
Design notes       : Fails fast with a clear LLMProviderError if GROQ_API_KEY is missing rather
                     than surfacing opaque authentication errors deep inside agent loops.
"""

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq
from pydantic import SecretStr

from app.llm.base import LLMProvider, LLMProviderError


class GroqProvider(LLMProvider):
    """LLMProvider backed by the Groq Cloud inference API."""

    provider_name = "groq"

    def __init__(
        self,
        api_key: str,
        model_name: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def get_chat_model(self, temperature: float = 0.0) -> BaseChatModel:
        """Instantiate ChatGroq configured for deterministic tool calling."""
        if not self.api_key:
            raise LLMProviderError("GROQ_API_KEY is not configured.")
        kwargs: dict[str, str] = {}
        if self.model_name.startswith("openai/gpt-oss"):
            kwargs["reasoning_effort"] = "low"
        return ChatGroq(
            model=self.model_name,
            api_key=SecretStr(self.api_key),
            temperature=temperature,
            timeout=self.timeout_seconds,
            max_retries=2,
            **kwargs,  # type: ignore[arg-type]
        )

    def check_health(self) -> tuple[bool, str]:
        """Verify GROQ_API_KEY is present and Groq models endpoint responds."""
        if not self.api_key:
            return False, "GROQ_API_KEY is missing"
        try:
            resp = httpx.get(
                "https://api.groq.com/openai/v1/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=3.0,
            )
            if resp.status_code == 200:
                return True, f"groq reachable ({self.model_name})"
            return False, f"groq returned HTTP {resp.status_code}"
        except httpx.HTTPError as exc:
            return False, f"groq unreachable: {exc}"
