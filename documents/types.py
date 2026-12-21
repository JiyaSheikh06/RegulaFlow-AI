"""Document types the review can recognise, and how each links to the compliance checklist.

A type only says what KIND of document something looks like. It never says that the
document is genuine, approved or legally valid. area_keys must match keys in agents/areas.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DocType:
    key: str
    label: str
    area_keys: tuple
    keywords: tuple                  # lower-case phrases for the offline (no-AI) classifier
    expects_name: bool = True        # should it name the business?
    expects_registration_no: bool = False
    expects_expiry: bool = False     # does this kind usually show an expiry date?


DOC_TYPES: dict[str, DocType] = {
    t.key: t
    for t in (
        DocType(
            "food_licence", "Food business licence or registration", ("licensing", "premises"),
            ("food authority", "food licence", "food license", "food business licence",
             "food business license", "licence to operate", "license to operate"),
            expects_registration_no=True, expects_expiry=True,
        ),
        DocType(
            "tax_registration", "Tax registration (income tax or sales tax)", ("sales_tax", "income_tax"),
            ("national tax number", "ntn", "sales tax registration", "strn", "tax registration",
             "punjab revenue authority", "federal board of revenue"),
            expects_registration_no=True,
        ),
        DocType(
            "business_registration", "Business or company registration", (),
            ("certificate of incorporation", "partnership deed", "registrar of firms",
             "firm registration", "incorporation"),
            expects_registration_no=True,
        ),
        DocType(
            "environmental", "Environmental approval or permit", ("environment",),
            ("environmental protection", "environmental approval", "environmental permit",
             "environmental clearance", "environment protection"),
            expects_registration_no=True,
        ),
        DocType(
            "health_certificate", "Staff medical or health certificate", ("handlers",),
            ("medical fitness", "fit for food handling", "medical certificate", "health certificate",
             "typhoid", "medically fit"),
            expects_name=False, expects_expiry=True,
        ),
        DocType(
            "lab_report", "Food or water test report", ("quality",),
            ("laboratory", "test report", "analysis report", "water test", "lab report"),
            expects_name=False,
        ),
        DocType(
            "premises", "Lease, rent or ownership of premises", (),
            ("tenancy", "rent agreement", "lease agreement", "lease deed", "tenancy agreement", "landlord"),
            expects_name=False,
        ),
        DocType(
            "personal_id", "Personal identity document", (),
            ("national identity card", "identity card", "cnic", "passport"),
            expects_name=False,
        ),
        DocType("other", "Other or unrecognised document", (), (), expects_name=False),
    )
}


def type_label(key: str) -> str:
    t = DOC_TYPES.get(key)
    return t.label if t else "Not identified yet"


def keyword_type(text: str) -> Optional[str]:
    """Best match by keyword count, or None when nothing (or a tie) matches."""
    low = text.casefold()
    scores = {}
    for t in DOC_TYPES.values():
        hits = sum(1 for k in t.keywords if re.search(r"\b" + re.escape(k) + r"\b", low))
        if hits:
            scores[t.key] = hits
    if len(scores) > 1:
        scores.pop("personal_id", None)  # an ID mention next to real business words is not an ID document
    if not scores:
        return None
    best = max(scores.values())
    winners = [k for k, v in scores.items() if v == best]
    return winners[0] if len(winners) == 1 else None