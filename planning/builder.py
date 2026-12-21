"""Builds candidate tasks from the assessment and the document reviews. Pure rules, no AI."""
from __future__ import annotations

import re
from datetime import date

from agents.schemas import STATUS_CONDITIONAL, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE, STATUS_VERIFY
from documents.checklist import related_area_names
from documents.dates import SOON_DAYS, expiry_state, fmt
from documents.types import type_label
from planning.rules import PRIORITY_RANK, make_key, official_deadline, priority_for

MAX_TASKS = 40
NOT_DETERMINED = "Not determined"
GAP_KEY = "gap:not-covered"
KIND_ORDER = {"requirement": 0, "gap": 1, "document": 2}
_CITATION = re.compile(r"\s*\[\s*S\d+(?:\s*,\s*S\d+)*\s*\]")

TITLE_PREFIX = {
    STATUS_MANDATORY: "Meet this requirement: ",
    STATUS_CONDITIONAL: "Check whether this applies to you: ",
    STATUS_VERIFY: "Confirm with the authority: ",
}
ACTION = {
    STATUS_MANDATORY: "Read the official source below, make sure your business meets this requirement, "
                      "and keep any records or documents that show it.",
    STATUS_CONDITIONAL: "Check the conditions against your business. If they apply, follow the official "
                        "source below. If you are unsure, ask {authority}.",
    STATUS_VERIFY: "Our sources could not confirm this. Ask {authority} directly before relying on it.",
}
DOC_STATUS_TEXT = {
    "reviewed": "no issues flagged", "needs_review": "needs manual review", "possibly_expired": "possibly expired",
    "unreadable": "could not be read", "failed": "review failed", "not_reviewed": "not reviewed",
}


def clean_text(text: str) -> str:
    return " ".join(_CITATION.sub("", text or "").split())


def _authority(department: str) -> str:
    return "the relevant authority" if not department or department == NOT_DETERMINED else department


def _sources(requirement: dict) -> list:
    sources = requirement.get("sources") or []
    cited = [s for s in sources if s.get("cited")]
    return (cited or sources)[:3]


def _related_docs_note(requirement: dict, docs: list) -> str:
    related = [d for d in docs if requirement["area"] in related_area_names(d["document_type"])]
    if not related:
        return ""
    names = ", ".join(f'{d["filename"]} ({DOC_STATUS_TEXT.get(d["review_status"], "not reviewed")})' for d in related[:3])
    return (f"Related document(s) you uploaded: {names}. Uploading is optional, and an automatic review "
            "does not confirm that a requirement is met.")


def _requirement_task(r: dict, docs: list, today: date) -> dict:
    status = r["applicability"]
    sources = _sources(r)
    priority, reason = priority_for(status)
    deadline = official_deadline(sources, today)
    return {
        "task_key": make_key("req", r["area"], r["requirement_name"], r["department"]),
        "kind": "requirement",
        "title": (TITLE_PREFIX[status] + r["requirement_name"])[:250],
        "priority": priority, "priority_reason": reason,
        "area": r["area"], "related_requirement": r["requirement_name"][:290],
        "department": r["department"], "applicability": status,
        "required_documents": list(r.get("required_documents") or []),
        "sources": sources,
        "due_date": deadline[0] if deadline else None,
        "due_date_evidence": deadline[1] if deadline else "",
        "needs_review": bool(r.get("needs_review")), "review_reason": r.get("review_reason") or "",
        "parts": {
            "summary": clean_text(r.get("explanation")),
            "conditions": list(r.get("conditions") or []),
            "action": ACTION[status].format(authority=_authority(r["department"])),
            "docs_note": _related_docs_note(r, docs),
        },
    }


def _gap_task(topics: list) -> dict:
    priority, reason = priority_for(STATUS_VERIFY)
    return {
        "task_key": GAP_KEY, "kind": "gap",
        "title": "Ask the relevant authorities about topics our sources do not cover yet",
        "priority": priority, "priority_reason": reason,
        "area": "Topics without a verified source", "related_requirement": "Topics not covered by current sources",
        "department": NOT_DETERMINED, "applicability": STATUS_VERIFY,
        "required_documents": [], "sources": [], "due_date": None, "due_date_evidence": "",
        "needs_review": True, "review_reason": "No verified source in our knowledge base covers these topics.",
        "parts": {
            "summary": "Our verified sources do not cover these topics yet, so we cannot say whether they apply "
                       "to your business: " + "; ".join(topics) + ".",
            "action": "Check each topic directly with the relevant authority before relying on anything about it.",
        },
    }


def _document_tasks(docs: list, by_name: dict, today: date) -> list:
    tasks = []
    for d in docs:
        expiry = d.get("expiry_date")
        review = d.get("review") or {}
        links = review.get("checklist_links") or []
        link = links[0] if links else {}
        source_requirement = by_name.get(link.get("requirement", ""))
        name = d["filename"]
        parts = None

        if expiry and expiry_state(expiry, today) == "expired":
            kind, priority = "expired", "high"
            title = f"Check whether this document has expired: {name}"
            reason = "The expiry date printed on your document is in the past."
            parts = {"summary": f'The expiry date read from "{name}" is {fmt(expiry)}, which is in the past. This is the '
                                "date printed on your document, not an official deadline, and it was read automatically "
                                "so it may be wrong.",
                     "action": "Check the original document. If it has expired, ask the issuing authority how to renew it."}
        elif expiry and expiry_state(expiry, today) == "soon":
            kind, priority = "expiry", "medium"
            title = f"Check the expiry date: {name}"
            reason = f"The date printed on your document is within {SOON_DAYS} days."
            parts = {"summary": f'The expiry date read from "{name}" is {fmt(expiry)}, within {SOON_DAYS} days. This is '
                                "the date printed on your document, not an official deadline, and it was read "
                                "automatically so it may be wrong.",
                     "action": "Check the original document and ask the issuing authority what renewing involves."}
        elif d["review_status"] in ("needs_review", "unreadable", "failed"):
            kind = "review"
            priority = "low" if d["review_status"] == "failed" else "medium"
            title = f"Review this document manually: {name}"
            reason = "Some details of this document could not be confirmed automatically."
            points = list(review.get("missing") or [])[:3]
            points += [c["detail"] for c in (review.get("checks") or []) if c.get("result") == "review"][:2]
            parts = {"summary": d.get("review_summary") or "This document needs a manual check.",
                     "extra": ("Points to check: " + "; ".join(points) + ".") if points else "",
                     "action": "Compare the document with the details found, and upload a clearer copy if it could not be read."}
        else:
            continue

        tasks.append({
            "task_key": f'doc:{d["id"]}:{kind}', "kind": "document", "title": title[:250],
            "priority": priority, "priority_reason": reason,
            "area": link.get("area") or "Your documents",
            "related_requirement": (link.get("requirement") or type_label(d["document_type"]))[:290],
            "department": link.get("department") or "", "applicability": link.get("applicability") or "",
            "required_documents": [], "sources": _sources(source_requirement)[:2] if source_requirement else [],
            "due_date": None, "due_date_evidence": "",
            "needs_review": True, "review_reason": "Read automatically from your document. Please check the original.",
            "parts": parts,
        })
    return tasks


def compose(parts: dict) -> str:
    blocks = [parts.get("summary") or ""]
    if parts.get("conditions"):
        blocks.append("Conditions: " + "; ".join(parts["conditions"]) + ".")
    if parts.get("extra"):
        blocks.append(parts["extra"])
    blocks.append("What to do: " + parts["action"])
    if parts.get("docs_note"):
        blocks.append(parts["docs_note"])
    return "\n\n".join(b for b in blocks if b)


def build_candidates(assessment: dict, docs: list, today: date) -> tuple[list, list, dict]:
    requirements = assessment.get("requirements") or []
    by_name = {r["requirement_name"]: r for r in requirements}
    stats = {"informational": 0, "not_applicable": 0, "gap_topics": []}
    found: dict = {}

    for r in requirements:
        status = r["applicability"]
        if status == STATUS_INFO:
            stats["informational"] += 1
        elif status == STATUS_NOT_APPLICABLE:
            stats["not_applicable"] += 1
        elif status == STATUS_VERIFY and not r.get("sources"):
            if r["area"] not in stats["gap_topics"]:
                stats["gap_topics"].append(r["area"])
        elif status in TITLE_PREFIX:
            task = _requirement_task(r, docs, today)
            found.setdefault(task["task_key"], task)  # a repeated requirement never makes a second task

    if stats["gap_topics"]:
        found[GAP_KEY] = _gap_task(stats["gap_topics"])
    for task in _document_tasks(docs, by_name, today):
        found.setdefault(task["task_key"], task)

    ordered = sorted(found.values(), key=lambda c: (PRIORITY_RANK[c["priority"]], KIND_ORDER[c["kind"]], c["title"].casefold()))
    notes = []
    if len(ordered) > MAX_TASKS:
        ordered = ordered[:MAX_TASKS]
        notes.append(f"Only the {MAX_TASKS} highest-priority tasks were created.")
    skipped = stats["informational"] + stats["not_applicable"]
    if skipped:
        notes.append(f"{skipped} informational or not applicable item(s) in your assessment did not need a task.")
    return ordered, notes, stats