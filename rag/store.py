"""ChromaDB access for the PUBLIC regulatory index only."""
from __future__ import annotations

import logging
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from rag.config import CHROMA_DIR, COLLECTION_NAME

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_client():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR), settings=ChromaSettings(anonymized_telemetry=False))


def get_collection():
    """The regulatory collection, or None if it has not been built yet."""
    try:
        return get_client().get_collection(COLLECTION_NAME)
    except Exception:
        logger.debug("Regulatory collection not found")
        return None