"""
FastMCP stdio server exposing semantic search over past campaign insights (`memory`).

Role in the system : Gives Analyst, Recommender, and Reporter agents read access to FAISS memory.
Read this after    : backend/app/memory/faiss_store.py
Key functions      : search_past_insights
Design notes       : Loads the persisted FAISS index from disk; if missing, rebuilds it from
                     PostgreSQL `insights` automatically so first run works smoothly.
                     Runnable standalone via `python -m app.mcp_servers.memory_server`.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.memory.faiss_store import FaissStore

mcp = FastMCP("memory")


def search_past_insights_data(
    query: str,
    client_id: int | None = None,
    top_k: int = 5,
    store: FaissStore | None = None,
    session: Session | None = None,
) -> list[dict[str, Any]]:
    """Search past insights via FaissStore, rebuilding from DB if no index exists yet."""
    active_store = store or FaissStore()
    if not active_store.load():
        if session is not None:
            active_store.rebuild_from_db(session)
        else:
            with session_scope() as db_sess:
                active_store.rebuild_from_db(db_sess)

    matches = active_store.search(query=query, client_id=client_id, top_k=top_k)
    return [m.model_dump() for m in matches]


@mcp.tool()
def search_past_insights(
    query: str,
    client_id: int | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Search past campaign insights, approved/rejected actions, and report learnings.

    Args:
        query: Natural-language topic or campaign symptom to search for.
        client_id: Optional client ID filter.
        top_k: Maximum number of matching insights to return (default 5).
    """
    return search_past_insights_data(query=query, client_id=client_id, top_k=top_k)


if __name__ == "__main__":
    mcp.run(transport="stdio")
