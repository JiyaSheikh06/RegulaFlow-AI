"""Generate, store, list and update the signed-in user's action plan.

owner_id always comes from the server-side session (core.auth.current_user_id).
Task ids from the browser are always checked against owner_id.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date
from typing import Optional

from core.assessment_service import load_latest_assessment
from core.business_service import load_business
from core.database import get_session
from core.document_service import list_documents_view
from db import crud
from planning.agent import build_plan
from planning.rules import PRIORITIES, PRIORITY_RANK, STATUSES, normalise_status

logger = logging.getLogger(__name__)
MAX_NOTES_CHARS = 1000


class PlanError(Exception):
    """Carries a user-friendly message only."""


def generate_plan(owner_id: uuid.UUID, use_ai: bool, today: Optional[date] = None) -> dict:
    business = load_business(owner_id)
    if business is None:
        raise PlanError("Please complete your business profile first.")
    assessment = load_latest_assessment(owner_id, business["id"])
    if assessment is None:
        raise PlanError("Please run the Compliance Assessment first. The action plan is built from its results.")

    extra_notes = []
    try:
        docs = list_documents_view(owner_id, business["id"])
    except Exception:
        logger.warning("Could not load documents for the action plan")
        docs = []
        extra_notes.append("Your documents could not be read, so document tasks were skipped.")

    plan = build_plan(business, assessment, docs, use_ai, today or date.today())
    with get_session() as session:
        counts = crud.sync_tasks(session, owner_id, uuid.UUID(business["id"]), uuid.UUID(assessment["id"]), plan.candidates)
    return {**counts, "total": len(plan.candidates), "used_ai": plan.used_ai, "notes": plan.notes + extra_notes}


def _view(t) -> dict:
    return {
        "id": str(t.id), "title": t.title, "description": t.description or "",
        "priority": t.priority if t.priority in PRIORITIES else "medium",
        "priority_reason": t.priority_reason or "", "status": normalise_status(t.status),
        "kind": t.kind, "area": t.area, "related_requirement": t.related_requirement,
        "department": t.department, "applicability": t.applicability,
        "required_documents": list(t.required_documents or []), "sources": list(t.sources or []),
        "due_date": t.due_date, "due_date_evidence": t.due_date_evidence or "",
        "reminder_date": t.reminder_date, "needs_review": t.needs_review,
        "review_reason": t.review_reason or "", "notes": t.notes or "", "is_current": t.is_current,
        "created_at": t.created_at, "completed_at": t.completed_at,
    }


def load_plan(owner_id: uuid.UUID, business_id: str) -> list[dict]:
    with get_session() as session:
        tasks = [_view(t) for t in crud.list_tasks(session, owner_id, uuid.UUID(business_id)) if t.task_key]
    return sorted(tasks, key=lambda t: (PRIORITY_RANK[t["priority"]], t["created_at"]))


def set_task_status(owner_id: uuid.UUID, task_id: uuid.UUID, status: str) -> None:
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    with get_session() as session:
        if crud.update_task_status(session, owner_id, task_id, status) is None:
            raise LookupError("Task not found.")


def save_task_notes(owner_id: uuid.UUID, task_id: uuid.UUID, reminder_date: Optional[date], notes: str) -> None:
    notes = (notes or "").strip()
    if len(notes) > MAX_NOTES_CHARS:
        raise PlanError(f"Please keep your notes under {MAX_NOTES_CHARS} characters.")
    if reminder_date is not None and not date(2000, 1, 1) <= reminder_date <= date(2100, 12, 31):
        raise PlanError("Please choose a reminder date between 2000 and 2100.")
    with get_session() as session:
        if crud.update_task_notes(session, owner_id, task_id, reminder_date, notes) is None:
            raise LookupError("Task not found.")


def remove_task(owner_id: uuid.UUID, task_id: uuid.UUID) -> None:
    with get_session() as session:
        outcome = crud.delete_task(session, owner_id, task_id)
    if outcome is None:
        raise LookupError("Task not found.")
    if outcome is False:
        raise PlanError("Only tasks that are no longer in your plan can be removed.")