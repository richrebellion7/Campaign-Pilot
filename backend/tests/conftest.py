"""
Shared pytest fixtures for unit and integration test suites.

Role in the system : Provides isolated in-memory database sessions and deterministic seeded data.
Read this after    : backend/pyproject.toml
Key functions      : create_sqlite_views, db_engine, db_session, seeded_session
Design notes       : Uses in-memory SQLite for fast unit/integration tests when Postgres is not
                     running locally, while keeping Postgres dialect SQL in views/migrations.
"""

from collections.abc import Generator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base
from scripts.generate_synthetic_data import seed_database

SQLITE_VIEWS_SQL = (
    """
    CREATE VIEW IF NOT EXISTS v_campaigns AS
    SELECT
        c.id AS campaign_id,
        c.client_id,
        cl.name AS client_name,
        cl.industry AS client_industry,
        c.channel,
        c.name AS campaign_name,
        c.objective,
        c.daily_budget,
        c.status,
        c.notes,
        c.created_at
    FROM campaigns AS c
    JOIN clients AS cl ON cl.id = c.client_id;
    """,
    """
    CREATE VIEW IF NOT EXISTS v_daily_metrics AS
    SELECT
        dm.id AS metric_id,
        dm.campaign_id,
        c.client_id,
        cl.name AS client_name,
        c.channel,
        c.name AS campaign_name,
        c.objective,
        c.daily_budget,
        c.status,
        dm.date,
        dm.impressions,
        dm.clicks,
        dm.spend,
        dm.conversions,
        dm.revenue,
        CASE WHEN dm.impressions > 0
            THEN ROUND(CAST(dm.clicks AS REAL) / dm.impressions, 6) ELSE NULL END AS ctr,
        CASE WHEN dm.clicks > 0
            THEN ROUND(dm.spend / dm.clicks, 4) ELSE NULL END AS cpc,
        CASE WHEN dm.clicks > 0
            THEN ROUND(CAST(dm.conversions AS REAL) / dm.clicks, 6)
            ELSE NULL END AS conversion_rate,
        CASE WHEN dm.conversions > 0
            THEN ROUND(dm.spend / dm.conversions, 4) ELSE NULL END AS cpa,
        CASE WHEN dm.spend > 0
            THEN ROUND(dm.revenue / dm.spend, 4) ELSE NULL END AS roas
    FROM daily_metrics AS dm
    JOIN campaigns AS c ON c.id = dm.campaign_id
    JOIN clients AS cl ON cl.id = c.client_id;
    """,
)


def create_sqlite_views(engine: Engine) -> None:
    """Create SQLite equivalents of v_campaigns and v_daily_metrics for local tests."""
    with engine.begin() as conn:
        for stmt in SQLITE_VIEWS_SQL:
            conn.execute(text(stmt))


@pytest.fixture()
def db_engine() -> Generator[Engine, None, None]:
    """Yield an isolated in-memory SQLite engine with tables and analytical views."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    create_sqlite_views(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Yield a clean SQLAlchemy session bound to the in-memory test engine."""
    factory = sessionmaker(
        bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def seeded_session(db_session: Session, tmp_path: Path) -> tuple[Session, dict[str, object]]:
    """Return a session seeded deterministically up to 2026-12-10 plus ground truth."""
    gt_path = tmp_path / "ground_truth.json"
    gt = seed_database(db_session, end_date=date(2026, 12, 10), ground_truth_path=gt_path)
    db_session.commit()
    return db_session, gt


class FakeChatModel(BaseChatModel):
    """Deterministic scripted chat model emitting predetermined tool calls and answers."""

    responses: list[AIMessage]
    cursor: int = 0
    seen_messages: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Return self since scripted AIMessages already specify tool_calls."""
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen_messages.append(list(messages))
        idx = min(self.cursor, len(self.responses) - 1)
        self.cursor += 1
        # Assign a unique message ID per turn so LangGraph's add_messages appends rather than
        # replacing an earlier turn's AIMessage in place when responses repeat.
        msg = self.responses[idx].model_copy(update={"id": f"fake-msg-{self.cursor}"})
        return ChatResult(generations=[ChatGeneration(message=msg)])
