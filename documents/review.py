"""Turns the extraction and analysis into a review: flags, checks, missing items and a status.

Nothing here decides legal validity, authenticity or government approval. Every result is
a prompt for a person to compare the document with the original.
"""
from __future__ import annotations

import difflib
import re
from datetime import date
from typing import Optional

from documents.analyze import Analysis
from documents.checklist import links_for, required_documents_named
from documents.dates import SOON_DAYS, expiry_state, fmt
from documents.extract import LOW_CONFIDENCE, ExtractedText
from documents.types import DOC_TYPES

NAME_OK, NAME_PARTIAL = 0.85, 0.6
_LEGAL_WORDS = {"pvt", "private", "ltd", "limited", "llc", "co", "company", "and", "the", "of", "ms", "m", "s", "mr", "mrs"}


def _tokens(name: str) -> list[str]:
    words = re.findall(r"\w+", name.casefold())
    return [w for w in words if w not in _LEGAL_WORDS] or words


def name_similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    sa, sb = " ".join(ta), " ".join(tb)
    if sa == sb:
        return 1.0
    ratio = difflib.SequenceMatcher(None, sa, sb).ratio()
    contained = set(ta) <= set(tb) or set(tb) <= set(ta)
    return max(ratio, 0.9 if contained else 0.0)


def _check(name: str, result: str, detail: str) -> dict:
    return {"name": name, "result": result, "detail": detail}   # result: ok | review | info


def _iso(field: Optional[dict]) -> Optional[date]:
    try:
        return date.fromisoformat(field["value"]) if field else None
    except (KeyError, TypeError, ValueError):
        return None


def _extraction_info(ext: ExtractedText) -> dict:
    return {"method": ext.method, "pages": ext.pages, "ocr_pages": ext.ocr_pages,
            "confidence": round(ext.confidence, 1) if ext.confidence is not None else None}


def review_document(analysis: Optional[Analysis], extracted: ExtractedText, business_name: str,
                    requirements: Optional[list], today: date) -> dict:
    """requirements is the list from the latest Compliance Assessment, or None if there is none."""
    flags = [{"level": "review", "message": w} for w in extracted.warnings]

    # ---- nothing could be read
    if analysis is None or not extracted.text.strip():
        flags.append({"level": "review", "message": "No text could be read from this document."})
        return {
            "document_type": "other", "fields": {"other_details": []}, "issue_date": None, "expiry_date": None,
            "review_status": "unreadable",
            "review_summary": "Could not read: no text could be extracted, so this document needs manual review.",
            "review": {"flags": flags, "checks": [], "missing": [], "checklist_links": [],
                       "required_documents_named": [], "notes": [], "extraction": _extraction_info(extracted),
                       "type_source": "none"},
            "extraction_method": extracted.method, "ocr_confidence": extracted.confidence, "used_ai": False,
        }

    flags += [{"level": lvl, "message": msg} for lvl, msg in analysis.flags]
    fields = analysis.fields
    doc_type = DOC_TYPES.get(analysis.doc_type, DOC_TYPES["other"])
    checks: list[dict] = []
    missing: list[str] = []
    notes: list[str] = []

    # ---- OCR quality
    if extracted.ocr_pages > 0:
        conf = extracted.confidence
        if conf is not None and conf < LOW_CONFIDENCE:
            flags.append({"level": "review", "message": f"The scan quality is low (OCR confidence about {conf:.0f}%). Values read from it may be wrong."})
        else:
            flags.append({"level": "info", "message": "Part of this document was read with OCR, which can make mistakes. Please compare the values with the original."})

    if analysis.doc_type == "personal_id":
        flags.append({"level": "warning", "message": "This looks like a personal identity document. RegulaFlow AI does not need it. Consider deleting it."})

    # ---- business name
    name = fields.get("business_name")
    if doc_type.expects_name:
        if name and business_name:
            score = name_similarity(name["value"], business_name)
            if score >= NAME_OK:
                checks.append(_check("Business name", "ok", "Matches the name in your business profile."))
            elif score >= NAME_PARTIAL:
                checks.append(_check("Business name", "review", "Similar to, but not the same as, the name in your business profile. A registered name and a trade name can differ."))
            else:
                checks.append(_check("Business name", "review", "Different from the name in your business profile. A registered name and a trade name can differ, so please check."))
        elif not name:
            missing.append("Business name was not found")

    # ---- registration number
    if fields.get("registration_number"):
        checks.append(_check("Registration number", "info", "A number was found. Its format was not checked against any official register."))
    elif doc_type.expects_registration_no:
        missing.append("Registration, licence or certificate number was not found")

    # ---- dates
    issue, expiry = _iso(fields.get("issue_date")), _iso(fields.get("expiry_date"))
    if issue:
        ambiguous = fields["issue_date"].get("ambiguous")
        if issue > today:
            checks.append(_check("Issue date", "review", f"The issue date ({fmt(issue)}) is in the future."))
        elif ambiguous:
            checks.append(_check("Issue date", "review", f"Read as {fmt(issue)} (day first), but it could also be read month first. Please check it."))
        else:
            checks.append(_check("Issue date", "ok", f"Read as {fmt(issue)}."))
    elif doc_type.expects_expiry:
        missing.append("Issue date was not found")

    expired = False
    if expiry:
        ambiguous = fields["expiry_date"].get("ambiguous")
        note = " The date could also be read month first." if ambiguous else ""
        state = expiry_state(expiry, today)
        if state == "expired":
            expired = True
            checks.append(_check("Expiry date", "review", f"The expiry date read from the document ({fmt(expiry)}) is in the past, so the document may have expired. Please check the original.{note}"))
        elif ambiguous:
            checks.append(_check("Expiry date", "review", f"Read as {fmt(expiry)} (day first), but it could also be read month first. Please check it."))
        elif state == "soon":
            checks.append(_check("Expiry date", "info", f"The expiry date ({fmt(expiry)}) is within {SOON_DAYS} days."))
        else:
            checks.append(_check("Expiry date", "ok", f"Read as {fmt(expiry)}. It is in the future."))
    elif doc_type.expects_expiry:
        missing.append("Expiry date was not found")

    if issue and expiry and expiry < issue:
        checks.append(_check("Dates", "review", "The expiry date is earlier than the issue date."))

    # ---- checklist comparison
    if requirements is None:
        links, named = [], []
        notes.append("Run the Compliance Assessment to compare this document with your checklist.")
    else:
        links = links_for(analysis.doc_type, requirements)
        named = required_documents_named(analysis.doc_type, requirements)
        if not doc_type.area_keys:
            notes.append("Your current official sources do not link this kind of document to a checklist item.")
        elif not links:
            notes.append("None of the requirements in your latest assessment relate to this kind of document.")
        else:
            notes.append("This document may relate to the checklist items below. Only the relevant authority can confirm that a requirement is met.")

    # ---- status
    points = (sum(1 for f in flags if f["level"] in ("review", "warning"))
              + sum(1 for c in checks if c["result"] == "review") + len(missing))
    if expired:
        status = "possibly_expired"
        summary = f"Possibly expired: the expiry date read from this document ({fmt(expiry)}) is in the past. Please check the original."
    elif points:
        status = "needs_review"
        summary = f"Needs manual review: {points} point{'s' if points != 1 else ''} could not be confirmed automatically. See the details."
    else:
        status = "reviewed"
        summary = "No issues were flagged by the automatic checks. This is not a verification, so please keep comparing with the original."

    return {
        "document_type": analysis.doc_type,
        "fields": {**fields, "other_details": analysis.details},
        "issue_date": issue, "expiry_date": expiry,
        "review_status": status, "review_summary": summary,
        "review": {"flags": flags, "checks": checks, "missing": missing, "checklist_links": links,
                   "required_documents_named": named, "notes": notes,
                   "extraction": _extraction_info(extracted), "type_source": analysis.type_source},
        "extraction_method": extracted.method, "ocr_confidence": extracted.confidence,
        "used_ai": analysis.used_ai,
    }