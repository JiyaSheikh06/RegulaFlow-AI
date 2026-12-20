"""Semantic retrieval from the regulatory knowledge base."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from rag.config import MAX_DISTANCE, TOP_K
from rag.embeddings import embed
from rag.store import get_collection

MAX_QUERY_CHARS = 1000


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    distance: float  # cosine distance: lower = more similar
    metadata: dict


@dataclass(frozen=True)
class RetrievalResult:
    status: str  # "ok" | "no_source" | "kb_empty"
    chunks: list[RetrievedChunk]
    closest_distance: Optional[float] = None


def retrieve(
    query: str,
    top_k: int = TOP_K,
    max_distance: float = MAX_DISTANCE,
    jurisdictions: Optional[Sequence[str]] = None,
) -> RetrievalResult:
    """Returns only passages closer than max_distance. If none qualify, status is 'no_source'."""
    collection = get_collection()
    if collection is None or collection.count() == 0:
        return RetrievalResult("kb_empty", [])

    query = " ".join((query or "").split())[:MAX_QUERY_CHARS]
    if not query:
        return RetrievalResult("no_source", [])

    where = {"jurisdiction": {"$in": list(jurisdictions)}} if jurisdictions else None
    found = collection.query(
        query_embeddings=embed([query]),
        n_results=min(top_k, collection.count()),
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    docs, metas, dists = found["documents"][0], found["metadatas"][0], found["distances"][0]
    if not docs:
        return RetrievalResult("no_source", [])

    chunks = [
        RetrievedChunk(text=d, distance=float(x), metadata=dict(m))
        for d, m, x in zip(docs, metas, dists)
        if x <= max_distance
    ]
    closest = float(min(dists))
    return RetrievalResult("ok" if chunks else "no_source", chunks, closest)