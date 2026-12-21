"""Shared constants and small rules for the Compliance Planning Agent."""
from __future__ import annotations

import hashlib
from datetime import date
from typing import Optional

from agents.schemas import STATUS_CONDITIONAL, STATUS_MANDATORY
from documents.dates import find_dates

STATUSES = {
    "pending": "Pending",
    "in_progress": "In Progress",
    "completed": "Completed",
    "under_review": "Under Review",
}
PRIORITIES = {"high": "High", "medium": "Medium", "low": "Low"}
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
_LEGACY_STATUS = {"not_started": "pending"}

# A due date is accepted ONLY when a cited official passage has one of these phrases followed by
# exactly one clear future date. Relative periods ("within 30 days") never become dates.
DEADLINE_PHRASES = ("on or before", "not later than", "no later than", "last date", "due date", "due on", "deadline")


def normalise_status(value) -> str:
    value = _LEGACY_STATUS.get(value or "", value or "")
    return value if value in STATUSES else "pending"


def priority_for(applicability: str) -> tuple[str, str]:
    """(priority, reason). Priorities come from the requirement's status, never from the AI."""
    if applicability == STATUS_MANDATORY:
        return "high", "A cited official source states this as a legal duty."
    if applicability == STATUS_CONDITIONAL:
        return "medium", "It applies only under certain conditions, so check them first."
    return "medium", "Our sources could not confirm this, so it needs checking with the authority."


def make_key(kind: str, *parts) -> str:
    raw = "|".join(" ".join(str(p).split()).casefold() for p in parts)
    return f"{kind}:{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:40]}"


def official_deadline(sources: list, today: date) -> Optional[tuple[date, str]]:
    """Returns (date, evidence) only when the cited passages give exactly one clear future date
    right after a deadline phrase. Otherwise None, so no deadline is ever invented."""
    found: dict = {}
    for source in sources:
        if not source.get("cited"):
            continue
        text = str(source.get("snippet") or "")
        low = text.lower()
        for phrase in DEADLINE_PHRASES:
            start = 0
            while True:
                index = low.find(phrase, start)
                if index < 0:
                    break
                start = index + len(phrase)
                hits = find_dates(text[start:start + 45])
                if not hits or hits[0].start > 20 or hits[0].ambiguous or hits[0].value < today:
                    continue
                end = start + hits[0].start + len(hits[0].raw)
                quote = " ".join(text[index:end].split())[:150]
                found.setdefault(hits[0].value, f'"{quote}" ({source.get("title", "official source")})')
    if len(found) != 1:
        return None
    value, evidence = next(iter(found.items()))
    return value, evidence