"""
CLI script to rebuild the derived FAISS index from PostgreSQL `insights` rows.

Role in the system : Reconstructs `./data/faiss` anytime the index is deleted or embeddings change.
Read this after    : backend/app/memory/faiss_store.py
Key functions      : rebuild_index, main
Design notes       : Supports `--embedder local|hash` (default `local`) for flexibility while
                     keeping PostgreSQL `insights` as the single source of truth.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.db.session import session_scope  # noqa: E402
from app.memory.embedder import HashingEmbedder, LocalEmbedder, TextEmbedder  # noqa: E402
from app.memory.faiss_store import FaissStore  # noqa: E402


def rebuild_index(use_hash_embedder: bool = False) -> int:
    """Rebuild and save the FAISS index from the configured database."""
    embedder: TextEmbedder = HashingEmbedder() if use_hash_embedder else LocalEmbedder()
    store = FaissStore(embedder=embedder)
    with session_scope() as session:
        count = store.rebuild_from_db(session)
    return count


def main() -> None:
    """CLI entrypoint for `make rebuild-index`."""
    parser = argparse.ArgumentParser(description="Rebuild FAISS index from Postgres insights.")
    parser.add_argument(
        "--hash-embedder", action="store_true", help="Use lightweight hash embedder."
    )
    args = parser.parse_args()
    count = rebuild_index(use_hash_embedder=args.hash_embedder)
    print(f"Rebuilt FAISS index with {count} insights.")


if __name__ == "__main__":
    main()
