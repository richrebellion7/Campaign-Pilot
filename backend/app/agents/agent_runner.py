"""
Reusable LangGraph tool-calling execution loop for CampaignPilot agents.

Role in the system : Runs a bounded model -> tool -> model LangGraph loop with untrusted-data
                     wrapping, token/cost accounting, trace recording, and structured parsing.
Read this after    : backend/app/agents/run_limits.py, backend/app/agents/untrusted_data.py
Key functions      : run_tool_agent, parse_agent_answer
Design notes       : Uses an explicit LangGraph StateGraph rather than opaque prebuilt loops so
                     step caps, timeouts, tool-output wrapping, and SSE callbacks behave identically
                     across Groq, Ollama, and FakeChatModel tests.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.agents.run_limits import RunLimitExceeded, RunLimits, RunTracker
from app.agents.untrusted_data import wrap_untrusted_tool_output
from app.llm.base import extract_token_usage
from app.llm.token_pricing import estimate_cost_usd
from app.logging_setup import truncate_for_log
from app.schemas.agent_models import AgentAnswer

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


class AgentGraphState(TypedDict):
    """LangGraph state carrying conversation messages and trace metadata."""

    messages: Annotated[list[AnyMessage], add_messages]


@dataclass
class AgentExecutionResult:
    """Complete result and telemetry produced by one agent run."""

    answer: AgentAnswer
    steps: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    est_cost_usd: float
    latency_ms: int
    status: str
    error: str | None = None


def _extract_json_block(text: str) -> str | None:
    """Extract JSON payload from fenced code blocks or raw JSON text."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return None


def parse_agent_answer(raw_content: str, extra_caveats: list[str] | None = None) -> AgentAnswer:
    """Parse raw model text into a validated AgentAnswer, falling back safely if plain text."""
    caveats = list(extra_caveats or [])
    candidate = _extract_json_block(raw_content)
    if candidate:
        try:
            parsed = AgentAnswer.model_validate(json.loads(candidate))
            for c in caveats:
                if c not in parsed.caveats:
                    parsed.caveats.append(c)
            return parsed
        except Exception:
            pass

    return AgentAnswer(
        answer_text=raw_content.strip() or "No answer generated.",
        caveats=caveats,
    )


def append_runtime_context(prompt: str, reference_date: date | None = None) -> str:
    """Append current ISO date and standard relative windows to keep tool queries accurate."""
    today = reference_date or date.today()
    d7 = (today - timedelta(days=6)).isoformat()
    d14 = (today - timedelta(days=13)).isoformat()
    d30 = (today - timedelta(days=29)).isoformat()
    return (
        f"{prompt.rstrip()}\n\n# Runtime dates\n"
        f"Today is {today.isoformat()}. Standard windows: "
        f"7d={d7}..{today.isoformat()}, 14d={d14}..{today.isoformat()}, "
        f"30d={d30}..{today.isoformat()}."
    )


def _compact_json_str(text: str) -> str:
    """Minify valid JSON strings to avoid wasting tokens on pretty-print whitespace."""
    try:
        return json.dumps(json.loads(text), separators=(",", ":"), default=str)
    except Exception:
        return text


def _format_tool_output(result: Any) -> str:
    """Serialize tool output deterministically, unwrapping MCP text content blocks."""
    if (
        isinstance(result, list)
        and result
        and all(
            isinstance(item, dict)
            and item.get("type") == "text"
            and isinstance(item.get("text"), str)
            for item in result
        )
    ):
        texts = [str(item["text"]) for item in result]
        if len(texts) == 1:
            return _compact_json_str(texts[0])
        try:
            parsed_items = [json.loads(t) for t in texts]
            return json.dumps(parsed_items, separators=(",", ":"), default=str)
        except Exception:
            return "\n".join(texts)
    if isinstance(result, str):
        return _compact_json_str(result)
    try:
        return json.dumps(result, separators=(",", ":"), default=str)
    except TypeError:
        return str(result)


def _recover_groq_agent_answer_tool_error(exc: Exception) -> AIMessage | None:
    """Recover if a model emits `tool_use_failed` calling `agent_answer` as a pseudo-tool."""
    raw_gen: str | None = None
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and isinstance(err.get("failed_generation"), str):
            raw_gen = err["failed_generation"]

    if raw_gen is None:
        msg = str(exc)
        if "agent_answer" not in msg.lower() or "failed_generation" not in msg:
            return None
        raw_gen = msg.split("failed_generation", 1)[1].replace("\\n", "\n")

    candidate = _extract_json_block(raw_gen)
    if not candidate:
        return None
    try:
        payload = json.loads(candidate)
        args = payload.get("arguments")
        if isinstance(args, dict) and "answer_text" in args:
            return AIMessage(content=json.dumps(args))
    except Exception:
        return None
    return None


async def _emit(callback: EventCallback | None, event: str, payload: dict[str, Any]) -> None:
    if callback is not None:
        await callback(event, payload)


async def run_tool_agent(
    chat_model: BaseChatModel,
    tools: list[BaseTool],
    system_prompt: str,
    user_question: str,
    provider_name: str,
    limits: RunLimits | None = None,
    on_event: EventCallback | None = None,
) -> AgentExecutionResult:
    """Execute a LangGraph tool-calling agent with guardrails and structured AgentAnswer output."""
    tracker = RunTracker(limits=limits or RunLimits.from_settings())
    tool_map: dict[str, BaseTool] = {tool.name: tool for tool in tools}
    bound_model = chat_model.bind_tools(tools) if tools else chat_model

    steps_trace: list[dict[str, Any]] = []
    injection_caveats: list[str] = []

    async def model_node(state: AgentGraphState) -> dict[str, list[AnyMessage]]:
        tracker.check_before_step()
        try:
            response = await bound_model.ainvoke(state["messages"])
        except Exception as exc:
            recovered = _recover_groq_agent_answer_tool_error(exc)
            if recovered is not None:
                tracker.record_step(0, 0)
                return {"messages": [recovered]}
            raise
        if isinstance(response, AIMessage):
            usage = extract_token_usage(response)
            tracker.record_step(usage.prompt_tokens, usage.completion_tokens)
            return {"messages": [response]}
        tracker.record_step(0, 0)
        return {"messages": [AIMessage(content=str(response))]}

    async def tool_node(state: AgentGraphState) -> dict[str, list[AnyMessage]]:
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return {"messages": []}

        tool_messages: list[AnyMessage] = []
        for call in last.tool_calls:
            tracker.check_before_step()
            name = call["name"]
            args = call.get("args", {})
            call_id = str(call.get("id") or name)
            await _emit(on_event, "tool_call", {"tool": name, "args": args})

            tool = tool_map.get(name)
            if tool is None:
                raw_output = f"Tool '{name}' is not available to this agent."
            else:
                try:
                    raw_result = await tool.ainvoke(args)
                    raw_output = _format_tool_output(raw_result)
                except Exception as exc:
                    raw_output = f"Tool '{name}' raised an error: {exc}"

            wrapped, suspicious = wrap_untrusted_tool_output(name, raw_output)
            if suspicious:
                caveat = (
                    f"Suspected prompt injection detected in '{name}' output "
                    f"({', '.join(suspicious)}); ignored."
                )
                if caveat not in injection_caveats:
                    injection_caveats.append(caveat)

            steps_trace.append(
                {
                    "tool": name,
                    "args": args,
                    "result_preview": truncate_for_log(raw_output),
                }
            )
            await _emit(
                on_event,
                "tool_result",
                {"tool": name, "result_preview": truncate_for_log(raw_output)},
            )
            tool_messages.append(ToolMessage(content=wrapped, tool_call_id=call_id, name=name))

        return {"messages": tool_messages}

    def route_after_model(state: AgentGraphState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentGraphState)
    graph.add_node("model", model_node)
    graph.add_node("tools", tool_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route_after_model, {"tools": "tools", END: END})
    graph.add_edge("tools", "model")
    compiled = graph.compile()

    initial_messages: list[AnyMessage] = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_question),
    ]

    try:
        final_state = await compiled.ainvoke({"messages": initial_messages})
        final_msg = final_state["messages"][-1]
        raw_text = str(final_msg.content) if hasattr(final_msg, "content") else str(final_msg)
        answer = parse_agent_answer(raw_text, extra_caveats=injection_caveats)
        status = "completed"
        error_msg = None
    except RunLimitExceeded as exc:
        status = "limit_exceeded"
        error_msg = str(exc)
        answer = AgentAnswer(
            answer_text=f"Stopped early because guardrail limit was reached: {exc}",
            caveats=[*injection_caveats, error_msg],
        )

    cost = estimate_cost_usd(provider_name, tracker.prompt_tokens, tracker.completion_tokens)
    return AgentExecutionResult(
        answer=answer,
        steps=steps_trace,
        prompt_tokens=tracker.prompt_tokens,
        completion_tokens=tracker.completion_tokens,
        est_cost_usd=cost,
        latency_ms=tracker.elapsed_ms(),
        status=status,
        error=error_msg,
    )
