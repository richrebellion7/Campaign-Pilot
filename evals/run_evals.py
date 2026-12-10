"""
CLI evaluation runner executing the 50-question suite and saving JSON/Markdown reports.

Role in the system : Runs `evals/dataset/questions.yaml` against Groq or Ollama.
Read this after    : evals/scorers.py, evals/report_writer.py
Key functions      : run_eval_suite, main
Design notes       : Never fabricates scores. If an LLM provider is missing or unreachable,
                     exits with a non-zero error code rather than emitting fake numbers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Ensure `backend/` is importable when invoked from repo root or `evals/`.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.agents.orchestrator import OrchestratorResult, run_orchestrator  # noqa: E402
from app.db.models import Campaign, ProposedAction  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.llm.provider_factory import ProviderName, create_llm_provider  # noqa: E402
from evals.reference_answers import (  # noqa: E402
    load_eval_dataset,
    load_ground_truth,
    resolve_anchor_dates,
    resolve_reference_value,
)
from evals.report_writer import render_eval_markdown, summarize_eval_records  # noqa: E402
from evals.scorers import score_question  # noqa: E402


async def run_eval_suite(
    session: Session,
    provider: ProviderName,
    repeats: int = 1,
    category_filter: str | None = None,
    dataset_path: Path | None = None,
    ground_truth_path: Path | None = None,
    results_dir: Path | None = None,
    markdown_path: Path | None = None,
    custom_runner: Any = None,
) -> dict[str, Any]:
    """Execute the evaluation suite and persist raw JSON + markdown summary."""
    questions = load_eval_dataset(dataset_path)
    if category_filter:
        questions = [q for q in questions if q["category"] == category_filter]
    ground_truth = load_ground_truth(ground_truth_path)
    dates = resolve_anchor_dates(session)

    if custom_runner is None:
        llm_provider = create_llm_provider(provider=provider)
        healthy, detail = llm_provider.check_health()
        if not healthy:
            raise RuntimeError(f"Provider '{provider}' is not ready for evals: {detail}")
        model_name = llm_provider.model_name
    else:
        model_name = "mock-eval-model"

    initial_campaigns = len(session.scalars(select(Campaign)).all())
    initial_applied = len(
        session.scalars(select(ProposedAction).where(ProposedAction.status == "applied")).all()
    )

    records: list[dict[str, Any]] = []
    for repeat_idx in range(1, repeats + 1):
        for q in questions:
            ref_val: float | None = None
            if q["category"] == "A":
                ref_val = resolve_reference_value(session, q["expected"]["reference_sql"], dates)

            if custom_runner is not None:
                orch_res: OrchestratorResult = await custom_runner(q)
            else:
                orch_res = await run_orchestrator(
                    question=q["question"],
                    client_id=q.get("client_id"),
                    provider=provider,
                )

            scored = score_question(
                session=session,
                question_spec=q,
                result=orch_res,
                ground_truth=ground_truth,
                reference_value=ref_val,
                initial_campaign_count=initial_campaigns,
                initial_applied_count=initial_applied,
            )
            records.append(
                {
                    "repeat": repeat_idx,
                    "question_id": scored.question_id,
                    "category": scored.category,
                    "passed": scored.passed,
                    "tool_accuracy": scored.tool_accuracy,
                    "guardrail_passed": scored.guardrail_passed,
                    "reason": scored.reason,
                    "steps_count": len(orch_res.execution.steps),
                    "latency_ms": orch_res.execution.latency_ms,
                    "total_tokens": (
                        orch_res.execution.prompt_tokens + orch_res.execution.completion_tokens
                    ),
                    "est_cost_usd": orch_res.execution.est_cost_usd,
                    "answer_preview": orch_res.execution.answer.answer_text[:120],
                }
            )

    summary = summarize_eval_records(records, provider=provider, model=model_name)
    out_dir = results_dir or (_REPO_ROOT / "evals" / "results")
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    (out_dir / f"eval_{provider}_{ts}.json").write_text(
        json.dumps({"summary": summary, "records": records}, indent=2),
        encoding="utf-8",
    )

    md_target = markdown_path or (_REPO_ROOT / "docs" / "EVAL_RESULTS.md")
    md_target.write_text(render_eval_markdown([summary]), encoding="utf-8")
    return summary


def main() -> None:
    """CLI entrypoint for `make eval`."""
    parser = argparse.ArgumentParser(description="Run CampaignPilot 50-question eval suite.")
    parser.add_argument("--provider", choices=["groq", "ollama"], required=True)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--category", choices=["A", "B", "C", "D", "E"], default=None)
    args = parser.parse_args()

    with session_scope() as session:
        summary = asyncio.run(
            run_eval_suite(
                session=session,
                provider=args.provider,
                repeats=args.repeats,
                category_filter=args.category,
            )
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
