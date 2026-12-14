"""
Analyst Agent for answering campaign performance questions and diagnosing anomalies.

Role in the system : Handles `data_question` and `diagnosis` intents using ads_data + memory tools.
Read this after    : backend/app/agents/agent_runner.py, backend/app/agents/prompts/analyst.md
Key functions      : load_analyst_prompt, run_analyst, main
Design notes       : Uses least-privilege MCP tool loading (`ads_data` + `memory` when enabled)
                     and supports a standalone CLI (`python -m app.agents.analyst_agent "..."`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from app.agents.agent_runner import (
    AgentExecutionResult,
    EventCallback,
    append_runtime_context,
    run_tool_agent,
)
from app.agents.run_limits import RunLimits
from app.llm.provider_factory import ProviderName, create_llm_provider
from app.mcp_client.mcp_tool_loader import open_tools_for_agent


def load_analyst_prompt() -> str:
    """Read the Analyst system prompt Markdown file with current runtime date context."""
    prompt_path = Path(__file__).resolve().parent / "prompts" / "analyst.md"
    return append_runtime_context(prompt_path.read_text(encoding="utf-8"))


async def run_analyst(
    question: str,
    provider: ProviderName | None = None,
    model: str | None = None,
    chat_model: BaseChatModel | None = None,
    tools: list[BaseTool] | None = None,
    limits: RunLimits | None = None,
    include_memory: bool = True,
    on_event: EventCallback | None = None,
) -> AgentExecutionResult:
    """Run the Analyst agent for a single natural-language question.

    Args:
        question: Plain-English analytical or diagnostic question.
        provider: Optional provider override (`groq` or `ollama`).
        model: Optional model override.
        chat_model: Injected chat model (used by tests with FakeChatModel).
        tools: Injected tools (if None, spawns MCP servers over stdio).
        limits: Optional execution caps; defaults to Settings.
        include_memory: Whether to also attach `memory` MCP server tools (M5+).
        on_event: Optional async callback for SSE streaming.
    """
    if chat_model is None:
        llm_provider = create_llm_provider(provider=provider, model=model)
        active_provider = llm_provider.provider_name
        resolved_model = llm_provider.get_chat_model(temperature=0.0)
    else:
        active_provider = provider or "groq"
        resolved_model = chat_model

    if tools is not None:
        return await run_tool_agent(
            chat_model=resolved_model,
            tools=tools,
            system_prompt=load_analyst_prompt(),
            user_question=question,
            provider_name=active_provider,
            limits=limits,
            on_event=on_event,
        )

    servers: tuple[str, ...] = ("ads_data", "memory") if include_memory else ("ads_data",)
    async with open_tools_for_agent("analyst", servers=servers) as resolved_tools:
        return await run_tool_agent(
            chat_model=resolved_model,
            tools=resolved_tools,
            system_prompt=load_analyst_prompt(),
            user_question=question,
            provider_name=active_provider,
            limits=limits,
            on_event=on_event,
        )


def main() -> None:
    """CLI entrypoint: `python -m app.agents.analyst_agent "your question"`."""
    parser = argparse.ArgumentParser(description="Run the CampaignPilot Analyst agent.")
    parser.add_argument("question", help="Natural-language question about campaign data.")
    parser.add_argument("--provider", choices=["groq", "ollama"], default=None)
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    result = asyncio.run(run_analyst(args.question, provider=args.provider, model=args.model))
    print(json.dumps(result.answer.model_dump(), indent=2))


if __name__ == "__main__":
    main()
