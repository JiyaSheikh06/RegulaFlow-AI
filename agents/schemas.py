"""Data shapes and status labels used by the Requirement Discovery Agent."""
from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, Field, field_validator

STATUS_MANDATORY = "Mandatory"
STATUS_CONDITIONAL = "Conditionally Applicable"
STATUS_NOT_APPLICABLE = "Not Applicable"
STATUS_INFO = "Informational"
STATUS_VERIFY = "Needs Verification"

STATUS_ORDER = [STATUS_MANDATORY, STATUS_CONDITIONAL, STATUS_VERIFY, STATUS_INFO, STATUS_NOT_APPLICABLE]
NATURES = ["Legal obligation", "General recommendation", "Unclear"]

VERIFIED = "Supported by verified source"
NEEDS_VERIFICATION = "Needs Verification"

PROFILE_KEYS = ("business_type", "business_structure", "province", "city", "staff_count", "operating_status")


def profile_fields(profile: dict) -> dict:
    """The part of the business profile an assessment depends on (used to detect a stale assessment)."""
    snapshot = {k: profile.get(k) for k in PROFILE_KEYS}
    snapshot["details"] = dict(profile.get("details") or {})
    return snapshot


def _text(value, limit: int = 700) -> str:
    return " ".join(str(value or "").split())[:limit]


def _match(value, allowed: list[str], default: str) -> str:
    wanted = _text(value, 80).casefold()
    for option in allowed:
        if option.casefold() == wanted:
            return option
    return default


def _str_list(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [t for t in (_text(v, 300) for v in value) if t][:8]


class LLMItem(BaseModel):
    """One requirement as returned by the model. Lenient: bad values are repaired, then
    guardrails.py decides what is trusted."""
    requirement_name: str = ""
    applicability: str = STATUS_VERIFY
    legal_nature: str = "Unclear"
    explanation: str = ""
    conditions: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    source_labels: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    needs_human_review: bool = False
    review_reason: str = ""

    @field_validator("requirement_name", mode="before")
    @classmethod
    def _name(cls, v):
        return _text(v, 250)

    @field_validator("explanation", "review_reason", mode="before")
    @classmethod
    def _long_text(cls, v):
        return _text(v, 900)

    @field_validator("applicability", mode="before")
    @classmethod
    def _applicability(cls, v):
        return _match(v, STATUS_ORDER, STATUS_VERIFY)

    @field_validator("legal_nature", mode="before")
    @classmethod
    def _nature(cls, v):
        return _match(v, NATURES, "Unclear")

    @field_validator("conditions", "required_documents", "source_labels", "missing_info", mode="before")
    @classmethod
    def _lists(cls, v):
        return _str_list(v)

    @field_validator("needs_human_review", mode="before")
    @classmethod
    def _flag(cls, v):
        return v is True or str(v).strip().lower() == "true"


class LLMReply(BaseModel):
    requirements: list[LLMItem] = Field(default_factory=list)


class Requirement(BaseModel):
    """A checked requirement, ready to display and store."""
    area: str
    requirement_name: str
    department: str
    applicability: str
    legal_nature: str
    explanation: str
    conditions: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)
    verification_status: str
    needs_review: bool
    review_reason: str = ""


class AssessmentResult(BaseModel):
    status: str  # completed | partial | kb_empty | llm_unavailable | llm_error
    message: str = ""
    requirements: list[Requirement] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    model_name: str = ""
    profile_snapshot: dict = Field(default_factory=dict)

    def counts(self) -> dict:
        found = Counter(r.applicability for r in self.requirements)
        return {s: found.get(s, 0) for s in STATUS_ORDER}