"""
Local text embedding abstraction backed by sentence-transformers.

Role in the system : Produces L2-normalized float32 embeddings for FAISS similarity search.
Read this after    : backend/app/config.py
Key functions      : TextEmbedder, LocalEmbedder, HashingEmbedder, create_embedder
Design notes       : Uses local sentence-transformers so embeddings work identically in both
                     Groq and Ollama modes (Groq has no embeddings API). Includes a fast
                     HashingEmbedder for deterministic offline unit tests without model downloads.
"""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from typing import Any

import numpy as np
from numpy.typing import NDArray

from app.config import get_settings


class TextEmbedder(ABC):
    """Interface for converting texts into L2-normalized float32 embedding vectors."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Return vector dimensionality."""

    @abstractmethod
    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """Embed a list of strings into shape `(len(texts), dimension)`."""


def _l2_normalize(vectors: NDArray[np.float32]) -> NDArray[np.float32]:
    """Normalize rows to unit L2 length so inner product equals cosine similarity."""
    if vectors.size == 0:
        return vectors
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    normalized: NDArray[np.float32] = (vectors / norms).astype(np.float32)
    return normalized


class LocalEmbedder(TextEmbedder):
    """Lazy-loading sentence-transformers embedder for production and local evals."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or get_settings().embedding_model
        self._model: Any = None
        self._dim: int | None = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
            self._dim = int(self._model.get_sentence_embedding_dimension())
        return self._model

    @property
    def dimension(self) -> int:
        """Return model embedding dimension (loads model lazily if needed)."""
        if self._dim is None:
            self._load()
        assert self._dim is not None
        return self._dim

    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """Encode texts into normalized float32 vectors."""
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        model = self._load()
        raw = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return np.asarray(raw, dtype=np.float32)


class HashingEmbedder(TextEmbedder):
    """Lightweight deterministic bag-of-words hashing embedder for fast unit tests."""

    def __init__(self, dim: int = 128) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        """Return fixed hashing vector dimension."""
        return self._dim

    def embed(self, texts: list[str]) -> NDArray[np.float32]:
        """Hash lowercase word tokens and bigrams into normalized float32 vectors."""
        mat = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = re.findall(r"[a-z0-9_]+", text.lower())
            for token in tokens:
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest()
                bucket = int.from_bytes(digest, "little") % self._dim
                mat[row_idx, bucket] += 1.0
        return _l2_normalize(mat)


def create_embedder(backend: str | None = None) -> TextEmbedder:
    """Instantiate the configured text embedder (`local` or lightweight `hash`)."""
    selected = backend or get_settings().embedding_backend
    if selected == "hash":
        return HashingEmbedder()
    if selected == "local":
        return LocalEmbedder()
    raise ValueError(f"Unsupported embedding backend: {selected}")
