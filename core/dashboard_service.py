"""Dashboard numbers, computed from the signed-in user's real records. Nothing here is hardcoded."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Optional

from agents.schemas import STATUS_ORDER, profile_fields
from core.assessment_service import load_latest_assessment
from core.business_service import load_business
from core.document_service import list_documents_view
from core.plan_service import load_plan
from planning.rules import PRIORITIES, STATUSES

ATTENTION_DOC_STATUSES = ("needs_review", "unreadable", "failed", "possibly_expired")
MAX_ACTIVITY = 8
MAX_DEADLINES = 6


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def _next_step(has_business: bool, has_assessment: bool, stale: bool, total_tasks: int,
               action_count: int, open_count: int) -> dict:
    if not has_business:
        return {"message": "Complete your business profile so we can personalise your guidance.",
                "label": "Complete profile", "page": "business_profile"}
    if not has_assessment:
        return {"message": "Run the Compliance Assessment to see which requirements may apply to your business.",
                "label": "Run assessment", "page": "compliance_assessment"}
    if stale:
        return {"message": "Your business profile has changed since your last assessment. Run it again so your results match.",
                "label": "Run assessment again", "page": "compliance_assessment"}
    if total_tasks == 0:
        return {"message": "Turn your assessment into an action plan you can track.",
                "label": "Generate action plan", "page": "action_plan"}
    if action_count:
        return {"message": f"{_plural(action_count, 'high-priority task')} still open. Start with these.",
                "label": "Open action plan", "page": "action_plan"}
    if open_count:
        return {"message": f"{_plural(open_count, 'task')} still open in your plan.",
                "label": "Open action plan", "page": "action_plan"}
    return {"message": "Every task in your plan is completed. Run the assessment again whenever your business changes.",
            "label": "Ask the assistant", "page": "ai_assistant"}


def summarize(business: Optional[dict], assessment: Optional[dict], tasks: list, docs: list, today: date) -> dict:
    """Pure function: turns the user's records into dashboard figures (easy to test)."""
    current = [t for t in tasks if t.get("is_current", True)]
    requirements = list((assessment or {}).get("requirements") or [])
    by_status = {key: sum(1 for t in current if t["status"] == key) for key in STATUSES}
    open_tasks = [t for t in current if t["status"] != "completed"]
    by_priority_open = {key: sum(1 for t in open_tasks if t["priority"] == key) for key in PRIORITIES}
    action_required = sorted(
        (t for t in open_tasks if t["priority"] == "high"),
        key=lambda t: (t["status"] != "in_progress", t["title"].casefold()),
    )
    total = len(current)
    done = by_status["completed"]

    deadlines = [
        {"title": t["title"], "due_date": t["due_date"], "days_left": (t["due_date"] - today).days,
         "evidence": t.get("due_date_evidence", ""), "status": t["status"]}
        for t in sorted((t for t in open_tasks if t.get("due_date")), key=lambda t: t["due_date"])
    ][:MAX_DEADLINES]
    reminders = [
        {"title": t["title"], "reminder_date": t["reminder_date"], "status": t["status"]}
        for t in sorted((t for t in open_tasks if t.get("reminder_date")), key=lambda t: t["reminder_date"])
    ][:MAX_DEADLINES]

    events = []
    if assessment and assessment.get("created_at"):
        events.append((_aware(assessment["created_at"]), "Compliance assessment run",
                       f"{_plural(len(requirements), 'requirement')} reviewed"))
    for t in current:
        if t.get("completed_at"):
            events.append((_aware(t["completed_at"]), "Task completed", t["title"]))
    for d in docs:
        if d.get("uploaded_at"):
            events.append((_aware(d["uploaded_at"]), "Document uploaded", d["filename"]))
    events.sort(key=lambda e: e[0], reverse=True)

    has_business, has_assessment = business is not None, assessment is not None
    stale = bool(business and assessment and assessment.get("profile_snapshot") != profile_fields(business))
    setup_steps = [
        ("Complete your business profile", has_business),
        ("Run the Compliance Assessment", has_assessment),
        ("Generate your action plan", bool(tasks)),
        ("Upload your documents (optional)", bool(docs)),
    ]
    return {
        "has_business": has_business, "has_assessment": has_assessment, "stale": stale,
        "requirements_total": len(requirements),
        "requirements_by_status": {s: sum(1 for r in requirements if r["applicability"] == s) for s in STATUS_ORDER},
        "review_items": sum(1 for r in requirements if r.get("needs_review")),
        "tasks_total": total, "by_status": by_status, "by_priority_open": by_priority_open,
        "completed": done, "pending": by_status["pending"], "in_progress": by_status["in_progress"],
        "under_review": by_status["under_review"], "open_total": len(open_tasks),
        "action_required": action_required, "completion_pct": round(100 * done / total) if total else 0,
        "deadlines": deadlines, "reminders": reminders,
        "documents_total": len(docs),
        "documents_attention": sum(1 for d in docs if d["review_status"] in ATTENTION_DOC_STATUSES),
        "activity": [{"when": w, "what": what, "detail": detail} for w, what, detail in events[:MAX_ACTIVITY]],
        "setup_steps": setup_steps, "setup_complete": all(done_ for _, done_ in setup_steps[:3]),
        "next_step": _next_step(has_business, has_assessment, stale, total, len(action_required), len(open_tasks)),
    }


def load_dashboard(owner_id: uuid.UUID, today: Optional[date] = None) -> dict:
    """Loads ONLY the signed-in user's records (owner_id comes from the server-side session)."""
    business = load_business(owner_id)
    assessment = load_latest_assessment(owner_id, business["id"]) if business else None
    tasks = load_plan(owner_id, business["id"]) if business else []
    docs = list_documents_view(owner_id, business["id"]) if business else []
    return {"business": business, "summary": summarize(business, assessment, tasks, docs, today or date.today())}