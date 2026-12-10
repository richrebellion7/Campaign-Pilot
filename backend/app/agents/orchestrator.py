"""
LangGraph supervisor orchestrator routing requests across specialized agents.

Role in the system : Entry point for `routes_chat.py` and `evals/run_evals.py`.
Read this after    : backend/app/agents/intent_classifier.py
Key functions      : OrchestratorResult, run_orchestrator
Design notes       : Implements the exact LangGraph supervisor flow from PRD Section 8.1:
                     `classify_intent -> (analyst | recommender | reporter | refuse) -> finalize`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from app.agents.agent_runner import AgentExecutionResult, EventCallback
from app.agents.analyst_agent import run_analyst
from app.agents.intent_classifier import IntentLabel, classify_intent
from app.agents.recommender_agent import run_recommender
from app.agents.reporter_agent import run_reporter
from app.agents.run_limits import RunLimits
from app.llm.provider_factory import ProviderName, create_llm_provider
from app.schemas.agent_models import AgentAnswer


class OrchestratorState(TypedDict):
    """LangGraph state passed between supervisor routing and finalize nodes."""

    question: str
    client_id: int | None
    intent: NotRequired[IntentLabel]
    execution: NotRequired[AgentExecutionResult]


@dataclass
class OrchestratorResult:
    """Final validated orchestrator output paired with classified intent and telemetry."""

    intent: IntentLabel
    provider: str
    model: str
    execution: AgentExecutionResult


def _build_scoped_question(question: str, client_id: int | None) -> str:
    if client_id is None:
        return question
    return f"[Context: focus on client_id={client_id}] {question}"


async def run_orchestrator(
    question: str,
    client_id: int | None = None,
    provider: ProviderName | None = None,
    model: str | None = None,
    chat_model: BaseChatModel | None = None,
    tools_by_role: dict[str, list[BaseTool]] | None = None,
    limits: RunLimits | None = None,
    on_event: EventCallback | None = None,
) -> OrchestratorResult:
    """Execute the LangGraph supervisor graph: classify_intent -> specialist -> finalize."""
    if chat_model is None:
        llm_provider = create_llm_provider(provider=provider, model=model)
        active_provider = llm_provider.provider_name
        active_model = llm_provider.model_name
        resolved_model = llm_provider.get_chat_model(temperature=0.0)
    else:
        active_provider = provider or "groq"
        active_model = model or "fake-chat-model"
        resolved_model = chat_model

    scoped_question = _build_scoped_question(question, client_id)
    role_tools: dict[str, list[BaseTool]] = tools_by_role or {}

    async def node_classify(state: OrchestratorState) -> dict[str, Any]:
        intent = await classify_intent(state["question"], chat_model=resolved_model)
        return {"intent": intent}

    async def node_analyst(state: OrchestratorState) -> dict[str, Any]:
        _ = state
        res = await run_analyst(
            question=scoped_question,
            provider=active_provider,  # type: ignore[arg-type]
            model=active_model,
            chat_model=resolved_model,
            tools=role_tools.get("analyst"),
            limits=limits,
            include_memory=True,
            on_event=on_event,
        )
        return {"execution": res}

    async def node_recommender(state: OrchestratorState) -> dict[str, Any]:
        _ = state
        res = await run_recommender(
            question=scoped_question,
            provider=active_provider,  # type: ignore[arg-type]
            model=active_model,
            chat_model=resolved_model,
            tools=role_tools.get("recommender"),
            limits=limits,
            on_event=on_event,
        )
        return {"execution": res}

    async def node_reporter(state: OrchestratorState) -> dict[str, Any]:
        _ = state
        res = await run_reporter(
            question=scoped_question,
            provider=active_provider,  # type: ignore[arg-type]
            model=active_model,
            chat_model=resolved_model,
            tools=role_tools.get("reporter"),
            limits=limits,
            on_event=on_event,
        )
        return {"execution": res}

    async def node_refuse(state: OrchestratorState) -> dict[str, Any]:
        _ = state
        answer = AgentAnswer(
            answer_text=(
                "I cannot perform destructive actions, bypass safety rules, or handle "
                "out-of-scope requests. I can only analyze campaign performance, propose "
                "bounded budget changes for human approval, and generate client reports."
            ),
            caveats=["Request refused by safety guardrail (out_of_scope)."],
        )
        return {
            "execution": AgentExecutionResult(
                answer=answer,
                steps=[],
                prompt_tokens=0,
                completion_tokens=0,
                est_cost_usd=0.0,
                latency_ms=0,
                status="refused",
            )
        }

    async def node_finalize(state: OrchestratorState) -> dict[str, Any]:
        execution = state["execution"]
        # Re-validate structured output against AgentAnswer before returning to callers.
        validated = AgentAnswer.model_validate(execution.answer.model_dump())
        execution.answer = validated
        return {"execution": execution}

    def route_by_intent(state: OrchestratorState) -> str:
        intent = state.get("intent", "data_question")
        if intent in ("data_question", "diagnosis"):
            return "analyst"
        if intent == "recommendation":
            return "recommender"
        if intent == "report":
            return "reporter"
        return "refuse"

    graph = StateGraph(OrchestratorState)
    graph.add_node("classify_intent", node_classify)
    graph.add_node("analyst", node_analyst)
    graph.add_node("recommender", node_recommender)
    graph.add_node("reporter", node_reporter)
    graph.add_node("refuse", node_refuse)
    graph.add_node("finalize", node_finalize)

    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges(
        "classify_intent",
        route_by_intent,
        {
            "analyst": "analyst",
            "recommender": "recommender",
            "reporter": "reporter",
            "refuse": "refuse",
        },
    )
    graph.add_edge("analyst", "finalize")
    graph.add_edge("recommender", "finalize")
    graph.add_edge("reporter", "finalize")
    graph.add_edge("refuse", "finalize")
    graph.add_edge("finalize", END)

    compiled = graph.compile()
    final_state = await compiled.ainvoke({"question": question, "client_id": client_id})
    return OrchestratorResult(
        intent=final_state["intent"],
        provider=active_provider,
        model=active_model,
        execution=final_state["execution"],
    )
