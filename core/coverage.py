"""Which locations have VERIFIED regulatory coverage, worked out from the real knowledge base.

Our sources are Punjab-wide and federal. Rules set by a city's own authorities are NOT covered
unless a source whose jurisdiction is that city has been indexed.
"""
from __future__ import annotations

import logging
from functools import lru_cache

from core.constants import SUPPORTED_CITIES

logger = logging.getLogger(__name__)
PROVINCE_LEVEL = frozenset({"Punjab", "Federal"})


@lru_cache(maxsize=1)
def kb_jurisdictions() -> frozenset:
    """Jurisdictions with at least one indexed passage. Cached per server process,
    so restart the app after re-ingesting."""
    try:
        from rag.store import get_collection

        collection = get_collection()
        if collection is None or collection.count() == 0:
            return frozenset()
        metas = collection.get(include=["metadatas"])["metadatas"]
        return frozenset(m.get("jurisdiction", "") for m in metas)
    except Exception:
        logger.warning("Could not read the knowledge base jurisdictions")
        return frozenset()


def _canonical(city: str) -> str:
    name = " ".join((city or "").split())
    for supported in SUPPORTED_CITIES:
        if supported.casefold() == name.casefold():
            return supported
    return name


def coverage_status(city: str) -> str:
    """'verified' | 'province' | 'pending' | 'unsupported'"""
    name = _canonical(city)
    present = kb_jurisdictions()
    if name in SUPPORTED_CITIES:
        if name in present:
            return "verified"
        return "province" if present & PROVINCE_LEVEL else "pending"
    return "unsupported"


def coverage_message(city: str) -> str:
    name = _canonical(city)
    status = coverage_status(name)
    if status == "verified":
        return f"Verified sources for {name} are available, together with Punjab-wide and federal sources."
    if status == "province":
        return (f"Our verified sources are Punjab-wide and federal, so they cover {name} at that level only. "
                f"Rules set by {name}'s local authorities are not covered and are marked Needs Verification.")
    if status == "pending":
        return (f"Verified regulatory sources have not been added yet, so requirements for {name} "
                "will be marked Needs Verification.")
    return (f"{name} is not one of our planned cities, and verified coverage for it has not been added. "
            "Punjab-wide sources are used as general guidance only. Rules set by your local authorities "
            "are not covered, so please confirm with them.")


def coverage_badge(status: str) -> tuple[str, str]:
    """(label, tone) for status_badge()."""
    return {
        "verified": ("Verified coverage", "success"),
        "province": ("Punjab-wide sources", "info"),
        "pending": ("Coverage being verified", "warning"),
    }.get(status, ("City not covered yet", "neutral"))