"""Compliance Planning Agent: assessment + documents + profile -> a list of tasks.

Tasks, priorities, related requirements, documents, sources and due dates all come from rules
and stored data. The AI may only reword one sentence per task, and every rewrite is checked.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from agents.schemas import profile_fields
from planning.builder import build_candidates, compose
from planning.wording import apply_wording


@dataclass
class PlanResult:
    candidates: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    used_ai: bool = False
    stats: dict = field(default_factory=dict)


def build_plan(business: dict, assessment: dict, docs: list, use_ai: bool, today: Optional[date] = None) -> PlanResult:
    today = today or date.today()
    candidates, notes, stats = build_candidates(assessment, docs, today)

    if (assessment.get("profile_snapshot") or {}) != profile_fields(business):
        notes.append("Your business profile has changed since the last assessment. Run the Compliance "
                     "Assessment again so this plan matches your current profile.")
    used_ai, wording_notes = apply_wording(candidates, use_ai)
    notes += wording_notes

    for candidate in candidates:
        candidate["description"] = compose(candidate.pop("parts"))
    return PlanResult(candidates=candidates, notes=notes, used_ai=used_ai, stats=stats)