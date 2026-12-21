"""Safety checks applied to every model answer before it is shown or stored."""
from __future__ import annotations

import re
from typing import Optional, Sequence

from agents.areas import Area
from agents.schemas import (
    NEEDS_VERIFICATION, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE, STATUS_VERIFY, VERIFIED,
    LLMItem, Requirement,
)
from rag.retrieve import RetrievedChunk

SNIPPET_CHARS = 300
NOT_DETERMINED = "Not determined"
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_LABEL = re.compile(r"\[?\s*S?\s*(\d+)\s*\]?", re.IGNORECASE)


def parse_labels(labels: Sequence[str], count: int) -> list[int]:
    """Turns ['S1', '[S3]', 'x'] into valid 1-based passage numbers."""
    found: list[int] = []
    for raw in labels:
        match = _LABEL.fullmatch(raw.strip())
        if match and 1 <= int(match.group(1)) <= count and int(match.group(1)) not in found:
            found.append(int(match.group(1)))
    return found


def _numbers(text: str) -> set[str]:
    text = re.sub(r"\[S\d+\]", " ", text)
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def unsupported_figures(texts: Sequence[str], passage_text: str) -> list[str]:
    """Numbers (fees, days, years...) in the model's text that do not appear in the source text."""
    return sorted(_numbers(" ".join(texts)) - _numbers(passage_text))


def source_dict(label: str, chunk: RetrievedChunk, cited: bool) -> dict:
    m = chunk.metadata
    text = chunk.text
    return {
        "label": label, "cited": cited, "title": m["title"], "department": m["department"],
        "jurisdiction": m["jurisdiction"], "source_url": m["source_url"], "page": int(m["page"]),
        "publication_date": m["publication_date"], "effective_date": m["effective_date"],
        "verification_date": m["verification_date"], "version": m["version"],
        "snippet": text[:SNIPPET_CHARS] + ("..." if len(text) > SNIPPET_CHARS else ""),
    }


def _related(chunks: Sequence[RetrievedChunk]) -> list[dict]:
    return [source_dict(f"S{i}", c, False) for i, c in enumerate(chunks[:2], start=1)]


def build_requirement(item: LLMItem, area_name: str, chunks: Sequence[RetrievedChunk]) -> Optional[Requirement]:
    if not item.requirement_name:
        return None

    numbers = parse_labels(item.source_labels, len(chunks))
    cited = [chunks[i - 1] for i in numbers]
    status, nature = item.applicability, item.legal_nature
    review = item.needs_human_review
    reasons = [item.review_reason] if item.review_reason else []

    if not item.explanation:
        status, review = STATUS_VERIFY, True
        reasons.append("No explanation was provided.")
    if status != STATUS_VERIFY and not cited:
        status, review = STATUS_VERIFY, True
        reasons.append("No supporting source was cited, so this could not be confirmed.")
    if status == STATUS_MANDATORY:
        if nature == "General recommendation":
            status = STATUS_INFO  # a recommendation is never shown as a legal duty
        elif nature != "Legal obligation":
            status, review = STATUS_VERIFY, True
            reasons.append("The sources do not clearly show that this is a legal obligation.")

    passage_text = " ".join(c.text for c in (cited or chunks))
    odd = unsupported_figures([item.explanation, *item.conditions, *item.required_documents], passage_text)
    if odd:
        review = True
        reasons.append("Contains figure(s) not found in the cited text (" + ", ".join(odd[:4]) + "). Please check the source.")

    if status in (STATUS_VERIFY, STATUS_NOT_APPLICABLE):
        review = True

    departments = list(dict.fromkeys(c.metadata["department"] for c in cited))
    sources = [source_dict(f"S{i}", chunks[i - 1], True) for i in numbers] or _related(chunks)
    verified = bool(cited) and status != STATUS_VERIFY and not odd

    return Requirement(
        area=area_name, requirement_name=item.requirement_name,
        department=" / ".join(departments) or NOT_DETERMINED,
        applicability=status, legal_nature=nature, explanation=item.explanation,
        conditions=item.conditions if cited else [],
        required_documents=item.required_documents if cited else [],
        sources=sources, verification_status=VERIFIED if verified else NEEDS_VERIFICATION,
        needs_review=review, review_reason=" ".join(reasons),
    )


def _verify_item(area: Area, explanation: str, reason: str, sources: list[dict]) -> Requirement:
    return Requirement(
        area=area.name, requirement_name=area.name, department=NOT_DETERMINED,
        applicability=STATUS_VERIFY, legal_nature="Unclear", explanation=explanation,
        sources=sources, verification_status=NEEDS_VERIFICATION, needs_review=True, review_reason=reason,
    )


def no_evidence_requirement(area: Area) -> Requirement:
    return _verify_item(
        area,
        "Our verified sources do not contain a passage on this topic yet, so we cannot say whether "
        "it applies to your business. Please check with the relevant authority.",
        "No verified source found for this topic.", [],
    )


def nothing_found_requirement(area: Area, chunks: Sequence[RetrievedChunk]) -> Requirement:
    return _verify_item(
        area,
        "The passages we found did not clearly state a requirement for this topic. Please check with "
        "the relevant authority.",
        "Related passages were found but none stated a clear requirement.", _related(chunks),
    )


def analysis_failed_requirement(area: Area, chunks: Sequence[RetrievedChunk]) -> Requirement:
    return _verify_item(
        area,
        "The AI analysis was not available for this topic. The closest passages are listed so you can "
        "read them yourself.",
        "AI analysis was unavailable for this topic.", _related(chunks),
    )