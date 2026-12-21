"""Save and load assessments for the signed-in user.

owner_id always comes from the server-side session (core.auth.current_user_id).
"""
from __future__ import annotations

import uuid
from typing import Optional

from agents.schemas import AssessmentResult
from core.database import get_session
from db import crud


def save_assessment(owner_id: uuid.UUID, business_id: str, result: AssessmentResult) -> None:
    data = {
        "status": result.status, "model_name": result.model_name,
        "profile_snapshot": result.profile_snapshot, "missing_info": result.missing_info, "notes": result.notes,
    }
    items = [r.model_dump() for r in result.requirements]
    with get_session() as session:
        crud.create_assessment(session, owner_id, uuid.UUID(business_id), data, items)


def load_latest_assessment(owner_id: uuid.UUID, business_id: str) -> Optional[dict]:
    with get_session() as session:
        found = crud.get_latest_assessment(session, owner_id, uuid.UUID(business_id))
        if found is None:
            return None
        assessment, items = found
        return {
            "id": str(assessment.id), "status": assessment.status, "model_name": assessment.model_name,
            "created_at": assessment.created_at, "profile_snapshot": dict(assessment.profile_snapshot or {}),
            "missing_info": list(assessment.missing_info or []), "notes": list(assessment.notes or []),
            "requirements": [
                {
                    "area": i.area, "requirement_name": i.requirement_name, "department": i.department,
                    "applicability": i.applicability, "legal_nature": i.legal_nature,
                    "explanation": i.explanation, "conditions": list(i.conditions or []),
                    "required_documents": list(i.required_documents or []), "sources": list(i.sources or []),
                    "verification_status": i.verification_status, "needs_review": i.needs_review,
                    "review_reason": i.review_reason or "",
                }
                for i in items
            ],
        }