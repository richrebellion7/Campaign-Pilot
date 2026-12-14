"""
Unit and integration tests for FAISS vector memory, insight_writer, and memory_server.

Role in the system : Verifies M5 acceptance criteria (add/search/persist/rebuild, client
                     filtering, insight creation, MCP tool exposure, and analyst citation).
Read this after    : backend/app/memory/faiss_store.py, backend/app/mcp_servers/memory_server.py
Key functions      : test_faiss_store_add_search_persist_and_rebuild,
                     test_memory_server_registers_tool_and_searches,
                     test_analyst_can_cite_seeded_insight
Design notes       : Uses HashingEmbedder so tests run fast and offline without downloading
                     HuggingFace model weights during unit test runs.
"""

import json
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from sqlalchemy.orm import Session

from app.agents.analyst_agent import run_analyst
from app.db.models import Campaign, ProposedAction
from app.mcp_servers.memory_server import mcp as memory_mcp
from app.mcp_servers.memory_server import search_past_insights_data
from app.memory.embedder import HashingEmbedder, LocalEmbedder, create_embedder
from app.memory.faiss_store import FaissStore
from app.memory.insight_writer import (
    record_approved_action_insight,
    record_rejected_action_insight,
)
from tests.conftest import FakeChatModel


def test_faiss_store_add_search_persist_and_rebuild(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify FAISS store rebuilds from Postgres insights, persists, loads, and filters."""
    session, gt = seeded_session
    index_dir = tmp_path / "faiss"
    embedder = HashingEmbedder(dim=128)
    store = FaissStore(index_dir=index_dir, embedder=embedder)

    rebuilt_count = store.rebuild_from_db(session)
    assert rebuilt_count == len(gt["seeded_insights"])
    assert store.index_path.exists()
    assert store.meta_path.exists()

    # Reload into a fresh FaissStore instance and search filtered by client_id=1.
    reloaded = FaissStore(index_dir=index_dir, embedder=embedder)
    assert reloaded.load() is True

    matches = reloaded.search("video hooks CPA fatigue", client_id=1, top_k=3)
    assert len(matches) >= 1
    assert all(m.client_id == 1 for m in matches)
    assert "fatigue" in matches[0].text.lower() or "cpa" in matches[0].text.lower()


def test_insight_writer_records_approved_and_rejected_notes(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify approved and rejected actions persist insights with reviewer notes to FAISS."""
    session, gt = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)

    campaign = session.get(Campaign, gt["scenarios"]["S1"]["campaign_id"])
    assert campaign is not None

    approved_action = ProposedAction(
        campaign_id=campaign.id,
        action_type="decrease_budget",
        params={"change_pct": -20.0},
        rationale="CPA jumped 3x due to creative fatigue.",
        evidence=[{"metric": "cpa", "value": 95.0, "period": "last_21d"}],
        confidence="high",
        status="applied",
    )
    session.add(approved_action)
    session.flush()

    ins_app = record_approved_action_insight(session, approved_action, campaign, store=store)
    assert "Approved decrease_budget" in ins_app.text

    rejected_action = ProposedAction(
        campaign_id=campaign.id,
        action_type="pause_campaign",
        params={},
        rationale="Temporary dip in conversions.",
        evidence=[{"metric": "conversions", "value": 10, "period": "last_7d"}],
        confidence="low",
        status="rejected",
    )
    session.add(rejected_action)
    session.flush()

    ins_rej = record_rejected_action_insight(
        session,
        rejected_action,
        campaign,
        note="Keep running for seasonal promo window.",
        store=store,
    )
    assert "Keep running for seasonal promo window." in ins_rej.text

    matches = store.search("seasonal promo window", client_id=campaign.client_id, top_k=2)
    assert any(m.insight_id == ins_rej.id for m in matches)


async def test_memory_server_registers_tool_and_searches(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify memory FastMCP exposes search_past_insights and returns matches."""
    session, _ = seeded_session
    tools = await memory_mcp.list_tools()
    assert {t.name for t in tools} == {"search_past_insights"}

    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    results = search_past_insights_data(
        query="missing GTM tag zero conversion",
        client_id=2,
        top_k=3,
        store=store,
        session=session,
    )
    assert len(results) >= 1
    assert any("gtm" in r["text"].lower() for r in results)


async def test_analyst_can_cite_seeded_insight(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify Analyst retrieves a seeded insight via memory tool and cites its ID."""
    session, gt = seeded_session
    store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    store.rebuild_from_db(session)
    expected_insight = gt["seeded_insights"][0]

    @tool
    def search_past_insights(
        query: str, client_id: int | None = None, top_k: int = 5
    ) -> list[dict[str, Any]]:
        """Search past campaign insights."""
        return search_past_insights_data(
            query=query, client_id=client_id, top_k=top_k, store=store, session=session
        )

    fake_llm = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "mem_1",
                        "name": "search_past_insights",
                        "args": {"query": "Glow Meta Prospecting fatigue", "client_id": 1},
                    }
                ],
            ),
            AIMessage(
                content=json.dumps(
                    {
                        "answer_text": (
                            f"Per insight #{expected_insight['id']}, refreshing video hooks "
                            "previously cut CPA by 28%."
                        ),
                        "key_figures": {"insight_id": float(expected_insight["id"])},
                        "referenced_campaign_ids": [gt["scenarios"]["S1"]["campaign_id"]],
                        "caveats": [],
                        "proposed_action_ids": [],
                    }
                )
            ),
        ]
    )

    result = await run_analyst(
        "Have we seen creative fatigue on Glow Meta Prospecting before?",
        chat_model=fake_llm,
        tools=[search_past_insights],
    )
    assert result.status == "completed"
    assert result.answer.key_figures["insight_id"] == float(expected_insight["id"])


def test_create_embedder_selects_configured_backend() -> None:
    """Verify lightweight hash backend and local backend factory selection."""
    assert isinstance(create_embedder("hash"), HashingEmbedder)
    assert isinstance(create_embedder("local"), LocalEmbedder)
