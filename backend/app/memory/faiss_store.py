"""
FAISS vector index store persisted on disk as a derived index over PostgreSQL insights.

Role in the system : Indexes historical insights and performs similarity retrieval per client.
Read this after    : backend/app/memory/embedder.py
Key functions      : FaissStore, add_insights, search, save, load, rebuild_from_db
Design notes       : Uses FAISS `IndexFlatIP` with L2-normalized vectors (cosine similarity).
                     PostgreSQL `insights` remains the canonical source of truth so this index
                     can be wiped and rebuilt anytime via `scripts/rebuild_faiss_index.py`.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import faiss
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Insight
from app.memory.embedder import TextEmbedder, create_embedder
from app.schemas.tool_models import InsightMatch


@dataclass
class IndexedInsightMeta:
    """Metadata stored alongside each FAISS vector slot."""

    insight_id: int
    client_id: int
    campaign_id: int | None
    channel: str | None
    text: str
    source: str
    created_at: str


class FaissStore:
    """Persistent FAISS IndexFlatIP store backed by an injectable TextEmbedder."""

    def __init__(
        self,
        index_dir: Path | None = None,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self.index_dir = index_dir or get_settings().faiss_index_dir
        self.embedder: TextEmbedder = embedder or create_embedder()
        self._index: Any = None
        self._metadata: list[IndexedInsightMeta] = []

    @property
    def index_path(self) -> Path:
        """Path to serialized FAISS binary index file."""
        return self.index_dir / "insights.faiss"

    @property
    def meta_path(self) -> Path:
        """Path to parallel JSON metadata list aligned with FAISS vector IDs."""
        return self.index_dir / "metadata.json"

    def _ensure_index(self) -> Any:
        if self._index is None:
            self._index = faiss.IndexFlatIP(self.embedder.dimension)
        return self._index

    def add_insights(self, items: list[IndexedInsightMeta]) -> list[int]:
        """Embed and append insight items to the in-memory FAISS index."""
        if not items:
            return []
        index = self._ensure_index()
        vectors = self.embedder.embed([item.text for item in items])
        start_id = len(self._metadata)
        index.add(vectors)
        self._metadata.extend(items)
        return list(range(start_id, start_id + len(items)))

    def search(
        self,
        query: str,
        client_id: int | None = None,
        top_k: int = 5,
    ) -> list[InsightMatch]:
        """Return top-k matching insights, filtering by client_id after vector search."""
        if not self._metadata or self._index is None or self._index.ntotal == 0:
            return []

        query_vec = self.embedder.embed([query])
        # Search all vectors (dataset is small agency insights) so post-filtering never misses hits.
        search_k = min(len(self._metadata), max(top_k * 5, len(self._metadata)))
        scores, indices = self._index.search(query_vec, search_k)

        matches: list[InsightMatch] = []
        for score, idx in zip(scores[0], indices[0], strict=True):
            if idx < 0 or idx >= len(self._metadata):
                continue
            meta = self._metadata[idx]
            if client_id is not None and meta.client_id != client_id:
                continue
            matches.append(
                InsightMatch(
                    insight_id=meta.insight_id,
                    client_id=meta.client_id,
                    campaign_id=meta.campaign_id,
                    channel=meta.channel,
                    text=meta.text,
                    source=meta.source,
                    score=round(float(score), 4),
                    created_at=meta.created_at,
                )
            )
            if len(matches) >= top_k:
                break
        return matches

    def save(self) -> None:
        """Persist FAISS index binary and JSON metadata to `index_dir`."""
        self.index_dir.mkdir(parents=True, exist_ok=True)
        index = self._ensure_index()
        faiss.write_index(index, str(self.index_path))
        payload = [asdict(item) for item in self._metadata]
        self.meta_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load(self) -> bool:
        """Load persisted index and metadata from disk; returns False if missing."""
        if not self.index_path.exists() or not self.meta_path.exists():
            return False
        self._index = faiss.read_index(str(self.index_path))
        raw_meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        self._metadata = [IndexedInsightMeta(**row) for row in raw_meta]
        return True

    def rebuild_from_db(self, session: Session) -> int:
        """Rebuild the FAISS index from scratch from PostgreSQL `insights` rows."""
        self._index = faiss.IndexFlatIP(self.embedder.dimension)
        self._metadata = []
        rows = list(session.scalars(select(Insight).order_by(Insight.id)).all())
        if not rows:
            self.save()
            return 0

        items = [
            IndexedInsightMeta(
                insight_id=row.id,
                client_id=row.client_id,
                campaign_id=row.campaign_id,
                channel=row.channel,
                text=row.text,
                source=row.source,
                created_at=row.created_at.isoformat(),
            )
            for row in rows
        ]
        embedding_ids = self.add_insights(items)
        for row, emb_id in zip(rows, embedding_ids, strict=True):
            row.embedding_id = emb_id
        session.flush()
        self.save()
        return len(rows)
