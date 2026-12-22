"""Read-only system status for the Settings page. Never exposes secret values."""
from __future__ import annotations

import logging

import streamlit as st

from core.config import get_settings

logger = logging.getLogger(__name__)


@st.cache_data(ttl=60, show_spinner=False)
def knowledge_base_status() -> dict:
    empty = {"ready": False, "error": False, "chunks": 0, "documents": 0, "departments": [], "jurisdictions": []}
    try:
        from rag.store import get_collection

        collection = get_collection()
        if collection is None or collection.count() == 0:
            return empty
        metas = collection.get(include=["metadatas"])["metadatas"]
        return {
            "ready": True, "error": False, "chunks": len(metas),
            "documents": len({m["title"] for m in metas}),
            "departments": sorted({m["department"] for m in metas}),
            "jurisdictions": sorted({m["jurisdiction"] for m in metas}),
        }
    except Exception:
        logger.exception("Knowledge base status check failed")
        return empty | {"error": True}


def ocr_ready() -> bool:
    try:
        from documents.extract import ocr_available

        return ocr_available()
    except Exception:
        return False


def check_ai_connection() -> tuple[bool, str]:
    """One tiny request to Groq. Returns (worked, message). The message never contains the key."""
    settings = get_settings()
    if not settings.groq_configured:
        return False, "GROQ_API_KEY is not set."
    try:
        from langchain_groq import ChatGroq

        llm = ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key, temperature=0,
                       max_tokens=5, timeout=20, max_retries=0)
        llm.invoke([("human", "Reply with the single word OK.")])
        return True, f"The AI service answered (model: {settings.groq_model})."
    except Exception as exc:
        logger.warning("AI connection test failed: %s", type(exc).__name__)
        return False, (f"The AI service did not answer ({type(exc).__name__}). "
                       "Check GROQ_API_KEY, GROQ_MODEL and your rate limits.")