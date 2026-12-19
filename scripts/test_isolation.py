"""Proves that one user cannot read another user's data.

Run:  python -m scripts.test_isolation
Creates two throw-away users, tests access, then deletes them.
"""
import uuid

from sqlalchemy import delete

from core.database import get_session
from db import crud
from db.models import Business, User


def main() -> None:
    tag = uuid.uuid4().hex[:8]
    with get_session() as s:
        a = User(email=f"a-{tag}@isolation.invalid", full_name="Isolation A", password_hash="not-a-real-hash")
        b = User(email=f"b-{tag}@isolation.invalid", full_name="Isolation B", password_hash="not-a-real-hash")
        s.add_all([a, b])
        s.flush()
        biz = Business(owner_id=a.id, name="A's business", business_type="cafe", city="Test")
        s.add(biz)
        s.flush()
        a_id, b_id, biz_id = a.id, b.id, biz.id

    try:
        with get_session() as s:
            assert crud.get_business(s, a_id, biz_id) is not None, "Owner should see own business"
            assert crud.get_business(s, b_id, biz_id) is None, "Other user must NOT see it"
            assert crud.list_businesses(s, b_id) == [], "Other user's list must be empty"
            assert crud.count_businesses(s, a_id) == 1
            assert crud.count_businesses(s, b_id) == 0
        print("PASS: user-level data isolation works.")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades to businesses


if __name__ == "__main__":
    main()