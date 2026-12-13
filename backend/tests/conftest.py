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


def create_sqlite_views(engine: Engine) -> None:
    """Create SQLite equivalents of v_campaigns and v_daily_metrics for local tests."""
    views_path = Path(__file__).resolve().parents[1] / "app" / "db" / "sqlite_views.sql"
    sql_text = views_path.read_text(encoding="utf-8")
    with engine.begin() as conn:
        for stmt in sql_text.split(";"):
            cleaned = stmt.strip()
            if cleaned:
                conn.execute(text(cleaned))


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
