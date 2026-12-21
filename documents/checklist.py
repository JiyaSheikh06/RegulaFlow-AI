"""Links a document type to the requirements in the user's latest Compliance Assessment.

A link means "this kind of document MAY relate to this requirement". It never means the
requirement is met. Only the relevant authority can confirm that.
"""
from __future__ import annotations

from typing import Optional

from agents.areas import AREAS
from agents.schemas import STATUS_CONDITIONAL, STATUS_MANDATORY, STATUS_VERIFY
from documents.types import DOC_TYPES

AREA_NAME = {a.key: a.name for a in AREAS}
RELEVANT = (STATUS_MANDATORY, STATUS_CONDITIONAL, STATUS_VERIFY)


def related_area_names(doc_type: str) -> set:
    t = DOC_TYPES.get(doc_type)
    return {AREA_NAME[k] for k in t.area_keys if k in AREA_NAME} if t else set()


def links_for(doc_type: str, requirements: Optional[list]) -> list[dict]:
    areas = related_area_names(doc_type)
    out = []
    for r in requirements or []:
        if r["area"] in areas and r["applicability"] in RELEVANT:
            out.append({"requirement": r["requirement_name"], "department": r["department"],
                        "applicability": r["applicability"], "area": r["area"]})
    return out[:8]


def required_documents_named(doc_type: str, requirements: Optional[list]) -> list[str]:
    areas = related_area_names(doc_type)
    names: list[str] = []
    for r in requirements or []:
        if r["area"] in areas:
            for name in r.get("required_documents", []):
                if name not in names:
                    names.append(name)
    return names[:8]


def overview(requirements: list, documents: list) -> list[dict]:
    """One row per checklist topic that some document type could relate to."""
    rows = []
    for key, area_name in AREA_NAME.items():
        type_keys = [k for k, t in DOC_TYPES.items() if key in t.area_keys]
        if not type_keys:
            continue
        reqs = [r for r in requirements if r["area"] == area_name and r["applicability"] in RELEVANT]
        if not reqs:
            continue
        rows.append({
            "area": area_name, "requirements": reqs,
            "document_types": [DOC_TYPES[k].label for k in type_keys],
            "documents": [d for d in documents if d["document_type"] in type_keys],
        })
    return rows