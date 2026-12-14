"""
Recommender Agent translating diagnostic evidence and insights into pending proposals.

Role in the system : Handles `recommendation` intents with least-privilege access to
                     ads_data, memory, and actions (`propose_action` only).
Read this after    : backend/app/agents/analyst_agent.py, backend/app/mcp_servers/actions_server.py
Key functions      : load_recommender_prompt, run_recommender
Design notes       : Collects created `proposed_action_ids` directly from tool results so the
                     final AgentAnswer always surfaces real DB action IDs for UI approval links.
"""

from __future__ import annotations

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

_UNUSED_RECOMMENDER_TOOLS: frozenset[str] = frozenset({"get_data_dictionary", "run_readonly_sql"})


def load_recommender_prompt() -> str:
    """Read the Recommender system prompt Markdown file with current runtime date context."""
    prompt_path = Path(__file__).resolve().parent / "prompts" / "recommender.md"
    return append_runtime_context(prompt_path.read_text(encoding="utf-8"))


def _extract_action_ids_from_steps(steps: list[dict[str, object]]) -> list[int]:
    """Collect any real `action_id` values returned by `propose_action` tool calls."""
    ids: list[int] = []
    for step in steps:
        if step.get("tool") != "propose_action":
            continue
        preview = str(step.get("result_preview", ""))
        try:
            payload = json.loads(preview)
            action_id = payload.get("action_id")
            if isinstance(action_id, int) and action_id not in ids:
                ids.append(action_id)
        except Exception:
            continue
    return ids


async def run_recommender(
    question: str,
    provider: ProviderName | None = None,
    model: str | None = None,
    chat_model: BaseChatModel | None = None,
    tools: list[BaseTool] | None = None,
    limits: RunLimits | None = None,
    on_event: EventCallback | None = None,
) -> AgentExecutionResult:
    """Run the Recommender agent and return structured AgentAnswer with proposed action IDs."""
    if chat_model is None:
        llm_provider = create_llm_provider(provider=provider, model=model)
        active_provider = llm_provider.provider_name
        resolved_model = llm_provider.get_chat_model(temperature=0.0)
    else:
        active_provider = provider or "groq"
        resolved_model = chat_model

    if tools is not None:
        result = await run_tool_agent(
            chat_model=resolved_model,
            tools=tools,
            system_prompt=load_recommender_prompt(),
            user_question=question,
            provider_name=active_provider,
            limits=limits,
            on_event=on_event,
        )
    else:
        async with open_tools_for_agent("recommender") as resolved_tools:
            focused_tools = [t for t in resolved_tools if t.name not in _UNUSED_RECOMMENDER_TOOLS]
            result = await run_tool_agent(
                chat_model=resolved_model,
                tools=focused_tools,
                system_prompt=load_recommender_prompt(),
                user_question=question,
                provider_name=active_provider,
                limits=limits,
                on_event=on_event,
            )

    for action_id in _extract_action_ids_from_steps(result.steps):
        if action_id not in result.answer.proposed_action_ids:
            result.answer.proposed_action_ids.append(action_id)
    return result
