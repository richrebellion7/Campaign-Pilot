"""
Local Ollama LLM provider implementation using langchain-ollama.

Role in the system : Supplies local tool-calling chat models behind LLMProvider.
Read this after    : backend/app/llm/base.py
Key functions      : OllamaProvider
Design notes       : Uses short HTTP timeouts on health checks and client_kwargs so an offline
                     Ollama daemon degrades gracefully with a clear error instead of hanging.
"""

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama

from app.llm.base import LLMProvider, LLMProviderError


class OllamaProvider(LLMProvider):
    """LLMProvider backed by a local Ollama HTTP daemon."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str,
        model_name: str,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def get_chat_model(self, temperature: float = 0.0) -> BaseChatModel:
        """Instantiate ChatOllama configured for local tool calling."""
        if not self.base_url:
            raise LLMProviderError("OLLAMA_BASE_URL is not configured.")
        return ChatOllama(
            model=self.model_name,
            base_url=self.base_url,
            temperature=temperature,
            client_kwargs={"timeout": self.timeout_seconds},
        )

    def check_health(self) -> tuple[bool, str]:
        """Ping Ollama `/api/tags` with a short timeout so offline mode never hangs."""
        try:
            resp = httpx.get(f"{self.base_url}/api/tags", timeout=2.0)
            if resp.status_code != 200:
                return False, f"ollama returned HTTP {resp.status_code}"
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            if any(self.model_name in name for name in models):
                return True, f"ollama reachable ({self.model_name})"
            return True, f"ollama reachable (model {self.model_name} not yet pulled)"
        except httpx.HTTPError as exc:
            return False, f"ollama unreachable at {self.base_url}: {exc}"
