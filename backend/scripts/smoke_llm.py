"""
Smoke script exercising one tool-calling round trip per configured LLM provider.

Role in the system : Manual verification tool for Milestone M2 against live Groq/Ollama APIs.
Read this after    : backend/app/llm/provider_factory.py
Key functions      : run_smoke_for_provider, main
Design notes       : Uses a minimal deterministic arithmetic tool and catches LLMProviderError
                     so missing keys or offline Ollama print a clear diagnostic without hanging.
"""

from __future__ import annotations

import argparse

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool

from app.llm.base import LLMProviderError, extract_token_usage
from app.llm.provider_factory import ProviderName, create_llm_provider
from app.llm.token_pricing import estimate_cost_usd


@tool
def multiply(a: int, b: int) -> int:
    """Multiply two integers and return the exact product."""
    return a * b


def run_smoke_for_provider(provider_name: ProviderName) -> bool:
    """Attempt one tool-calling round trip on the requested provider."""
    provider = create_llm_provider(provider=provider_name)
    healthy, detail = provider.check_health()
    print(f"[{provider_name}] health={healthy} ({detail})")
    if not healthy:
        return False

    try:
        model = provider.get_chat_model(temperature=0.0).bind_tools([multiply])
        response = model.invoke([HumanMessage(content="Use multiply to compute 17 * 23.")])
    except (LLMProviderError, Exception) as exc:
        print(f"[{provider_name}] invocation failed: {exc}")
        return False

    if isinstance(response, AIMessage):
        usage = extract_token_usage(response)
        cost = estimate_cost_usd(provider_name, usage.prompt_tokens, usage.completion_tokens)
        print(
            f"[{provider_name}] tool_calls={response.tool_calls} "
            f"tokens=({usage.prompt_tokens}, {usage.completion_tokens}) cost=${cost:.6f}"
        )
        return True
    return False


def main() -> None:
    """CLI entrypoint to smoke-test Groq, Ollama, or both."""
    parser = argparse.ArgumentParser(description="Smoke-test LLM tool calling.")
    parser.add_argument("--provider", choices=["groq", "ollama", "all"], default="all")
    args = parser.parse_args()

    targets: list[ProviderName] = ["groq", "ollama"] if args.provider == "all" else [args.provider]
    for target in targets:
        run_smoke_for_provider(target)


if __name__ == "__main__":
    main()
