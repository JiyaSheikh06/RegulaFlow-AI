"""Data shapes for the Regulatory Assistant, and loading the signed-in user's records."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Context:
    """Everything the assistant knows about the signed-in user. Nothing else is ever used."""
    business: Optional[dict] = None
    assessment: Optional[dict] = None
    tasks: list = field(default_factory=list)       # current tasks only
    documents: list = field(default_factory=list)
    today: date = field(default_factory=date.today)

    @property
    def requirements(self) -> list:
        return (self.assessment or {}).get("requirements") or []


@dataclass
class Reply:
    text: str
    status: str   # answered | needs_verification | no_source | from_records | needs_info | declined |
                  # greeting | kb_empty | llm_unavailable | llm_error
    sources: list = field(default_factory=list)
    actions: list = field(default_factory=list)      # (button label, page key)
    follow_ups: list = field(default_factory=list)   # suggested next questions
    notes: list = field(default_factory=list)        # cautions shown under the answer
    focus: str = ""                                  # requirement being discussed (for "this requirement")


def load_context(owner_id: uuid.UUID) -> Context:
    """Loads ONLY the signed-in user's records (owner_id comes from the server-side session)."""
    from core.assessment_service import load_latest_assessment
    from core.business_service import load_business
    from core.document_service import list_documents_view
    from core.plan_service import load_plan

    business = load_business(owner_id)
    if business is None:
        return Context()
    return Context(
        business=business,
        assessment=load_latest_assessment(owner_id, business["id"]),
        tasks=[t for t in load_plan(owner_id, business["id"]) if t["is_current"]],
        documents=list_documents_view(owner_id, business["id"]),
        today=date.today(),
    )