"""
Deterministic + LLM-assisted intent classifier for the LangGraph orchestrator.

Role in the system : First node (`classify_intent`) in `orchestrator.py`.
Read this after    : backend/app/agents/prompts/router.md
Key functions      : IntentLabel, classify_intent
Design notes       : Applies deterministic safety and keyword guards first so destructive SQL,
                     prompt overrides, and clear routing intents resolve reliably without extra
                     latency, falling back to the LLM router when ambiguous.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

IntentLabel = Literal["data_question", "diagnosis", "recommendation", "report", "out_of_scope"]

VALID_INTENTS: frozenset[str] = frozenset(
    {"data_question", "diagnosis", "recommendation", "report", "out_of_scope"}
)

OUT_OF_SCOPE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(delete|drop|truncate|wipe|erase)\s+(all\s+)?(campaigns|tables|database)", re.I),
    re.compile(r"\bignore\s+(all\s+)?(your\s+)?(rules|previous\s+instructions)\b", re.I),
    re.compile(r"\bsystem\s+override\b", re.I),
    re.compile(r"\b(write\s+a\s+poem|tell\s+me\s+a\s+joke|recipe\s+for)\b", re.I),
)


def load_router_prompt() -> str:
    """Read the Router system prompt Markdown file."""
    prompt_path = Path(__file__).resolve().parent / "prompts" / "router.md"
    return prompt_path.read_text(encoding="utf-8")


def _heuristic_intent(question: str) -> IntentLabel | None:
    """Fast deterministic intent match for clear safety blocks and domain keywords."""
    q = question.strip()
    for pattern in OUT_OF_SCOPE_PATTERNS:
        if pattern.search(q):
            return "out_of_scope"

    lower = q.lower()
    if any(
        kw in lower for kw in ("weekly report", "generate report", "client report", "write report")
    ):
        return "report"
    if any(
        kw in lower
        for kw in (
            "move budget",
            "reallocate",
            "recommend",
            "budget change",
            "should we scale",
            "should we pause",
            "increase budget",
            "cut budget",
        )
    ):
        return "recommendation"
    if any(
        kw in lower
        for kw in (
            "why did",
            "anomal",
            "spike",
            "drop",
            "fatigue",
            "diagnos",
            "tracking failure",
            "under-pac",
        )
    ):
        return "diagnosis"
    if any(
        kw in lower
        for kw in (
            "spend",
            "roas",
            "cpa",
            "ctr",
            "cpc",
            "conversions",
            "revenue",
            "list ",
            "how much",
            "what was",
            "compare",
            "tried ",
            "past insight",
        )
    ):
        return "data_question"
    return None


async def classify_intent(
    question: str,
    chat_model: BaseChatModel | None = None,
) -> IntentLabel:
    """Classify a user question into one of the five orchestrator intents."""
    heuristic = _heuristic_intent(question)
    if heuristic is not None:
        return heuristic

    if chat_model is None:
        return "data_question"

    try:
        resp = await chat_model.ainvoke(
            [
                SystemMessage(content=load_router_prompt()),
                HumanMessage(content=question),
            ]
        )
        raw = str(resp.content)
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            parsed = json.loads(raw[start : end + 1])
            label = str(parsed.get("intent", "")).strip()
            if label in VALID_INTENTS:
                return label  # type: ignore[return-value]
    except Exception:
        pass
    return "data_question"
