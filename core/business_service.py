"""Load and save the signed-in user's business profile.

owner_id is always passed in by the caller from the server-side session
(core.auth.current_user_id). Business ids from the browser are never trusted.
"""
from __future__ import annotations

import uuid
from typing import Optional

from core.database import get_session
from db import crud


def load_business(owner_id: uuid.UUID) -> Optional[dict]:
    with get_session() as session:
        items = crud.list_businesses(session, owner_id)
        if not items:
            return None
        b = items[0]  # MVP: one business per user
        return {
            "id": str(b.id),
            "name": b.name,
            "business_type": b.business_type,
            "business_structure": b.business_structure,
            "province": b.province,
            "city": b.city,
            "address": b.address or "",
            "staff_count": b.staff_count,
            "operating_status": b.operating_status,
            "details": dict(b.details or {}),
        }


def save_business(owner_id: uuid.UUID, fields: dict) -> None:
    """Updates the user's existing business, or creates the first one."""
    with get_session() as session:
        existing = crud.list_businesses(session, owner_id)
        if existing:
            crud.update_business(session, owner_id, existing[0].id, fields)
        else:
            crud.create_business(session, owner_id, fields)