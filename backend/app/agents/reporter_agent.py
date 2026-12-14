"""
Reporter Agent assembling, saving, and delivering weekly client performance reports.

Role in the system : Handles `report` intents with least-privilege access to
                     reporting, ads_data, and memory MCP servers.
Read this after    : backend/app/mcp_servers/reporting_server.py
Key functions      : load_reporter_prompt, run_reporter
Design notes       : Mirrors analyst_agent and recommender_agent via shared `run_tool_agent`.
"""

from __future__ import annotations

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


def load_reporter_prompt() -> str:
    """Read the Reporter system prompt Markdown file with current runtime date context."""
    prompt_path = Path(__file__).resolve().parent / "prompts" / "reporter.md"
    return append_runtime_context(prompt_path.read_text(encoding="utf-8"))


async def run_reporter(
    question: str,
    provider: ProviderName | None = None,
    model: str | None = None,
    chat_model: BaseChatModel | None = None,
    tools: list[BaseTool] | None = None,
    limits: RunLimits | None = None,
    on_event: EventCallback | None = None,
) -> AgentExecutionResult:
    """Run the Reporter agent for a weekly report generation request."""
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
            system_prompt=load_reporter_prompt(),
            user_question=question,
            provider_name=active_provider,
            limits=limits,
            on_event=on_event,
        )

    async with open_tools_for_agent("reporter") as resolved_tools:
        return await run_tool_agent(
            chat_model=resolved_model,
            tools=resolved_tools,
            system_prompt=load_reporter_prompt(),
            user_question=question,
            provider_name=active_provider,
            limits=limits,
            on_event=on_event,
        )
