"""
Computes live reference values from the seeded database for evaluation questions.

Role in the system : Resolves `{end_date}` / `{start_Nd}` SQL templates so Category A eval
                     answers remain exact even when data is re-seeded on a different date.
Read this after    : evals/dataset/questions.yaml
Key functions      : load_eval_dataset, resolve_reference_value
Design notes       : Uses `sql_guard` before executing any `reference_sql` against the DB.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import DailyMetric
from app.mcp_servers.sql_guard import validate_and_rewrite_sql


def load_eval_dataset(dataset_path: Path | None = None) -> list[dict[str, Any]]:
    """Load and validate the 50 evaluation questions from YAML."""
    path = dataset_path or (Path(__file__).resolve().parent / "dataset" / "questions.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    questions: list[dict[str, Any]] = data["questions"]
    return questions


def load_ground_truth(gt_path: Path | None = None) -> dict[str, Any]:
    """Load `ground_truth.json` produced by `generate_synthetic_data.py`."""
    path = gt_path or (Path(__file__).resolve().parent / "dataset" / "ground_truth.json")
    if not path.exists():
        return {"scenarios": {}, "seeded_insights": []}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def resolve_anchor_dates(session: Session) -> dict[str, str]:
    """Compute ISO date placeholders relative to the latest DailyMetric date in DB."""
    max_dt = session.scalar(select(func.max(DailyMetric.date))) or (
        date.today() - timedelta(days=1)
    )
    return {
        "end_date": max_dt.isoformat(),
        "start_7d": (max_dt - timedelta(days=6)).isoformat(),
        "start_10d": (max_dt - timedelta(days=9)).isoformat(),
        "start_14d": (max_dt - timedelta(days=13)).isoformat(),
        "start_30d": (max_dt - timedelta(days=29)).isoformat(),
        "start_60d": (max_dt - timedelta(days=59)).isoformat(),
    }


def resolve_reference_value(
    session: Session,
    reference_sql: str,
    dates: dict[str, str] | None = None,
) -> float:
    """Format a reference SQL query with anchor dates and return its numeric scalar result."""
    placeholders = dates or resolve_anchor_dates(session)
    formatted_sql = reference_sql.format(**placeholders)
    safe_sql = validate_and_rewrite_sql(formatted_sql, max_rows=10)
    val = session.execute(text(safe_sql)).scalar_one()
    return float(val or 0.0)
