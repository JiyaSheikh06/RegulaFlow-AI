"""Local embeddings with Sentence Transformers (no data leaves your machine)."""
from __future__ import annotations

from functools import lru_cache

from rag.config import EMBEDDING_MODEL


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer  # imported lazily: it is slow to load

    return SentenceTransformer(EMBEDDING_MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    vectors = _model().encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()