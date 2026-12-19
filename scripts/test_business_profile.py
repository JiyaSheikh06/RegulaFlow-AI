"""Checks form validation and that a business stays private to its owner.

Run:  python -m scripts.test_business_profile
Creates two throw-away users, tests, then deletes them.
"""
import uuid

from sqlalchemy import delete

from core.business_validators import validate_all, validate_step
from core.database import get_session
from db import crud
from db.models import User


def _draft() -> dict:
    return {
        "name": "Test Cafe", "category": "cafe", "structure": "sole_proprietorship",
        "province": "Punjab", "city_choice": "Lahore", "other_city": "", "address": "Test Road, Test Area",
        "employee_count": 4, "operating_status": "operating", "service_modes": ["dine_in"],
        "sells_packaged_food": False, "existing_licences": "",
    }


def check_validation() -> None:
    model, errors = validate_all(_draft())
    assert model and not errors, errors
    assert model.city == "Lahore"

    bad = _draft() | {"name": "", "category": None, "city_choice": None, "service_modes": []}
    assert validate_step(0, bad) and validate_step(1, bad) and validate_step(2, bad)

    other = _draft() | {"city_choice": "__other__", "other_city": "  lahore "}
    assert validate_all(other)[0].city == "Lahore"
    other["other_city"] = "Sialkot"
    assert validate_all(other)[0].city == "Sialkot"
    other["other_city"] = "12345"
    assert validate_step(1, other)
    print("PASS: validation rules work.")


def check_ownership() -> None:
    tag = uuid.uuid4().hex[:8]
    fields = validate_all(_draft())[0].to_db_fields()

    with get_session() as s:
        a = User(email=f"a-{tag}@profile-test.invalid", full_name="Profile A", password_hash="not-a-real-hash")
        b = User(email=f"b-{tag}@profile-test.invalid", full_name="Profile B", password_hash="not-a-real-hash")
        s.add_all([a, b])
        s.flush()
        a_id, b_id = a.id, b.id
        biz_id = crud.create_business(s, a_id, fields).id

    try:
        with get_session() as s:
            assert crud.update_business(s, b_id, biz_id, {"name": "Hacked"}) is None, "B must not edit A's business"
            assert crud.list_businesses(s, b_id) == []
            assert crud.update_business(s, a_id, biz_id, {"name": "Renamed Cafe"}).name == "Renamed Cafe"
        with get_session() as s:
            saved = crud.get_business(s, a_id, biz_id)
            assert saved.name == "Renamed Cafe" and saved.city == "Lahore" and saved.province == "Punjab"
            assert saved.details["service_modes"] == ["dine_in"]
        print("PASS: business profiles are saved, editable and private to their owner.")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades to businesses


if __name__ == "__main__":
    check_validation()
    check_ownership()