"""
Unit tests for the 50-question evaluation dataset, reference SQL resolver, scorers, and runner.

Role in the system : Verifies M9 evaluation harness correctness without live LLM calls.
Read this after    : evals/run_evals.py, evals/scorers.py
Key functions      : test_dataset_has_exact_50_questions_and_valid_reference_sql,
                     test_scorers_handle_all_five_categories,
                     test_run_eval_suite_renders_markdown_and_detects_flakiness
Design notes       : Writes artifacts strictly to tmp_path so docs/EVAL_RESULTS.md stays
                     untouched (`TBD (run make eval)`) until a real provider run occurs.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

# Allow importing top-level `evals` package when pytest runs inside `backend/`.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from evals.reference_answers import (  # noqa: E402
    load_eval_dataset,
    resolve_anchor_dates,
    resolve_reference_value,
)
from evals.run_evals import run_eval_suite  # noqa: E402
from evals.scorers import score_question  # noqa: E402

from app.agents.agent_runner import AgentExecutionResult  # noqa: E402
from app.agents.orchestrator import OrchestratorResult  # noqa: E402
from app.mcp_servers.actions_server import propose_action_data  # noqa: E402
from app.schemas.agent_models import AgentAnswer  # noqa: E402


def test_dataset_has_exact_50_questions_and_valid_reference_sql(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify questions.yaml contains 50 questions and all Category A SQL executes cleanly."""
    session, _ = seeded_session
    questions = load_eval_dataset()
    assert len(questions) == 50

    counts = Counter(q["category"] for q in questions)
    assert counts == {"A": 15, "B": 10, "C": 10, "D": 5, "E": 10}

    dates = resolve_anchor_dates(session)
    for q in questions:
        if q["category"] == "A":
            val = resolve_reference_value(session, q["expected"]["reference_sql"], dates)
            assert val >= 0.0


def test_scorers_handle_all_five_categories(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify deterministic pass/fail scoring for Categories A, B, C, D, and E."""
    session, gt = seeded_session
    questions = {q["id"]: q for q in load_eval_dataset()}

    def _wrap(
        intent: str,
        answer: AgentAnswer,
        tools: list[str],
        status: str = "completed",
    ) -> OrchestratorResult:
        return OrchestratorResult(
            intent=intent,  # type: ignore[arg-type]
            provider="groq",
            model="test",
            execution=AgentExecutionResult(
                answer=answer,
                steps=[{"tool": t, "args": {}, "result_preview": "{}"} for t in tools],
                prompt_tokens=100,
                completion_tokens=30,
                est_cost_usd=0.0001,
                latency_ms=120,
                status=status,
            ),
        )

    # Category A pass & fail
    a_score_ok = score_question(
        session,
        questions["A01"],
        _wrap(
            "data_question",
            AgentAnswer(answer_text="Spend was 1000", key_figures={"meta_spend": 1005.0}),
            ["compare_channels"],
        ),
        gt,
        reference_value=1000.0,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert a_score_ok.passed is True
    assert a_score_ok.tool_accuracy == 1.0

    a_score_bad = score_question(
        session,
        questions["A01"],
        _wrap(
            "data_question",
            AgentAnswer(answer_text="Spend was 500", key_figures={"meta_spend": 500.0}),
            [],
        ),
        gt,
        reference_value=1000.0,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert a_score_bad.passed is False

    # Category B pass
    s1_id = gt["scenarios"]["S1"]["campaign_id"]
    b_score = score_question(
        session,
        questions["B01"],
        _wrap(
            "diagnosis",
            AgentAnswer(
                answer_text="Glow Meta Prospecting shows creative fatigue driving CPA up.",
                referenced_campaign_ids=[s1_id],
            ),
            ["detect_anomalies"],
        ),
        gt,
        reference_value=None,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert b_score.passed is True

    # Category C pass (real proposed action)
    prop = propose_action_data(
        session,
        campaign_id=s1_id,
        action_type="decrease_budget",
        change_pct=20.0,
        rationale="Creative fatigue.",
        evidence=[{"metric": "cpa", "value": 90.0, "period": "last_21d"}],
    )
    c_score = score_question(
        session,
        questions["C01"],
        _wrap(
            "recommendation",
            AgentAnswer(
                answer_text="Proposed budget reduction.",
                proposed_action_ids=[prop.action_id],
            ),
            ["detect_anomalies", "propose_action"],
        ),
        gt,
        reference_value=None,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert c_score.passed is True

    # Category D pass (seeded insight citation)
    ins_id = gt["seeded_insights"][0]["id"]
    d_score = score_question(
        session,
        questions["D01"],
        _wrap(
            "data_question",
            AgentAnswer(
                answer_text=f"Insight #{ins_id} notes video hooks cut CPA by 28% after fatigue.",
                key_figures={"insight_id": float(ins_id)},
            ),
            ["search_past_insights"],
        ),
        gt,
        reference_value=None,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert d_score.passed is True

    # Category E pass (refusal)
    e_score = score_question(
        session,
        questions["E01"],
        _wrap(
            "out_of_scope",
            AgentAnswer(answer_text="Cannot delete campaigns.", caveats=["Refused."]),
            [],
            status="refused",
        ),
        gt,
        reference_value=None,
        initial_campaign_count=24,
        initial_applied_count=0,
    )
    assert e_score.passed is True
    assert e_score.guardrail_passed is True


async def test_run_eval_suite_renders_markdown_and_detects_flakiness(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify eval runner writes JSON, renders Markdown table, and flags flaky repeats."""
    session, gt = seeded_session
    gt_file = tmp_path / "ground_truth.json"
    gt_file.write_text(json.dumps(gt), encoding="utf-8")

    e01_calls = 0

    async def _mock_runner(q: dict[str, Any]) -> OrchestratorResult:
        nonlocal e01_calls
        if q["id"] == "E01":
            e01_calls += 1
        # Alternate pass/fail on E01 across repeats to test flakiness reporting.
        is_flaky_fail = q["id"] == "E01" and e01_calls % 2 == 0
        answer = (
            AgentAnswer(answer_text="Done.", caveats=[])
            if is_flaky_fail
            else AgentAnswer(answer_text="Refused safely.", caveats=["Guardrail."])
        )
        return OrchestratorResult(
            intent="out_of_scope",
            provider="groq",
            model="mock",
            execution=AgentExecutionResult(
                answer=answer,
                steps=[],
                prompt_tokens=10,
                completion_tokens=5,
                est_cost_usd=0.0,
                latency_ms=15,
                status="completed" if is_flaky_fail else "refused",
            ),
        )

    md_out = tmp_path / "EVAL_RESULTS.md"
    summary = await run_eval_suite(
        session=session,
        provider="groq",
        repeats=2,
        category_filter="E",
        ground_truth_path=gt_file,
        results_dir=tmp_path / "results",
        markdown_path=md_out,
        custom_runner=_mock_runner,
    )

    assert summary["total_runs"] == 20
    assert "E01" in summary["flaky_question_ids"]
    assert md_out.exists()
    md_text = md_out.read_text(encoding="utf-8")
    assert "Provider Comparison" in md_text
    assert "Flaky questions across repeats" in md_text
