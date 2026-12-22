"""Phase 8 system checks: registration and login, profile persistence, unsupported cities, invalid inputs,
API errors, missing documents and uncertain requirements.

  python -m scripts.test_system          offline and database checks
  python -m scripts.test_system --live   also checks a real invalid-key response from Groq (needs internet)
"""
import dataclasses
import sys
import uuid

from pydantic import ValidationError

import assistant.engine as engine
import core.coverage as coverage
from agents.schemas import STATUS_VERIFY
from assistant import records
from assistant.models import Context
from core.business_validators import validate_all, validate_step
from core.dashboard_service import summarize
from core.validators import LoginInput, RegisterInput
from documents.files import UploadError, validate_upload
from planning.agent import build_plan
from scripts.test_business_profile import _draft
from scripts.test_documents import raises
from scripts.test_phase7 import install, sample_ctx
from scripts.test_planning import ENV, OIL, PROD, RESTAURANT, TODAY, assessment_of, req
from scripts.test_planning import src as sample_src

FAILURES: list[str] = []
DOMAIN = "regulaflow-selftest.com"


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


# ---------------------------------------------------------------- 1. invalid inputs
def test_invalid_inputs() -> None:
    def bad_register(**changes) -> bool:
        base = dict(full_name="Test User", email=f"user@{DOMAIN}", password="Kitchen2026", confirm_password="Kitchen2026")
        try:
            RegisterInput(**(base | changes))
            return False
        except ValidationError:
            return True

    check(not bad_register(), "valid registration input is accepted")
    for label, changes in {
        "empty name": {"full_name": ""}, "invalid email": {"email": "abc"},
        "short password": {"password": "short1", "confirm_password": "short1"},
        "password without a number": {"password": "onlyletters", "confirm_password": "onlyletters"},
        "password without a letter": {"password": "12345678", "confirm_password": "12345678"},
        "different confirmation": {"confirm_password": "Different123"},
        "password over 72 bytes": {"password": "A1" + "b" * 80, "confirm_password": "A1" + "b" * 80},
    }.items():
        check(bad_register(**changes), f"registration rejects: {label}")
    for label, kwargs in {"empty password": {"email": f"u@{DOMAIN}", "password": ""}, "invalid email": {"email": "abc", "password": "x"}}.items():
        try:
            LoginInput(**kwargs)
            check(False, f"login rejects: {label}")
        except ValidationError:
            check(True, f"login rejects: {label}")

    d = _draft()
    check(validate_all(d)[0] is not None, "a valid business profile is accepted")
    cases = {
        "missing business name": (0, d | {"name": ""}), "no category": (0, d | {"category": None}),
        "no structure": (0, d | {"structure": None}), "province other than Punjab": (1, d | {"province": "Sindh"}),
        "address too short": (1, d | {"address": "abc"}),
        "city made of digits": (1, d | {"city_choice": "__other__", "other_city": "12345", "city": "12345"}),
        "negative employees": (2, d | {"employee_count": -1}), "too many employees": (2, d | {"employee_count": 10001}),
        "no service mode": (2, d | {"service_modes": []}), "packaged food not answered": (2, d | {"sells_packaged_food": None}),
        "licence note too long": (2, d | {"existing_licences": "x" * 501}),
    }
    for label, (step, draft) in cases.items():
        check(bool(validate_step(step, draft)), f"profile rejects: {label}")

    for name, data in (("virus.exe", b"MZ" + b"0" * 100), ("empty.pdf", b""), ("fake.pdf", b"plain text"), ("photo.png", b"%PDF-1.4 x")):
        check(raises(lambda: validate_upload(name, data)), f"upload rejects: {name}")

    calls = install("A food business may need a licence [S1].")
    engine.answer("licence zqx " * 100, sample_ctx())
    check(bool(calls) and calls[0].count("zqx") <= 45, "a very long question is cut to 500 characters before it reaches the AI")
    check(engine.answer("   ", sample_ctx()).status == "needs_info", "an empty question is rejected politely")


# ---------------------------------------------------------------- 2. unsupported cities
def test_coverage() -> None:
    original = coverage.kb_jurisdictions
    try:
        coverage.kb_jurisdictions = lambda: frozenset({"Punjab", "Federal"})
        check(coverage.coverage_status("Lahore") == "province" and coverage.coverage_status("  lahore ") == "province",
              "a planned city gets Punjab-wide coverage only")
        check("not covered" in coverage.coverage_message("Lahore"), "the message says local rules are not covered")
        check(coverage.coverage_status("Karachi") == "unsupported", "an unsupported city is recognised")
        message = coverage.coverage_message("Karachi")
        check("not been added" in message and "is available" not in message, "an unsupported city is never described as covered")
        check(coverage.coverage_badge("unsupported")[1] == "neutral", "an unsupported city gets a neutral badge")
        coverage.kb_jurisdictions = lambda: frozenset()
        check(coverage.coverage_status("Lahore") == "pending", "with an empty knowledge base nothing is described as covered")
        coverage.kb_jurisdictions = lambda: frozenset({"Punjab", "Federal", "Lahore"})
        check(coverage.coverage_status("Lahore") == "verified" and coverage.coverage_status("Multan") == "province",
              "city-level coverage is reported only when a source for that city exists")
    finally:
        coverage.kb_jurisdictions = original


# ---------------------------------------------------------------- 3. missing documents and uncertain requirements
def test_uncertain_and_missing() -> None:
    uncertain = [req(OIL, "Used cooking oil and food waste", STATUS_VERIFY, dept="Not determined", sources=[]),
                 req(PROD, "Product registration", STATUS_VERIFY, dept="Not determined", sources=[]),
                 req(ENV, "Environmental permission", STATUS_VERIFY, dept="EPA", sources=[sample_src(cited=False)])]
    plan = build_plan(RESTAURANT, assessment_of(uncertain), [], False, TODAY).candidates
    check(len(plan) == 2, "uncertain topics become one combined task plus one confirm-with-the-authority task")
    check(all(t["priority"] == "medium" and t["due_date"] is None and t["applicability"] == STATUS_VERIFY for t in plan),
          "uncertain requirements get no due date and are never High priority")
    check(not any("Meet this requirement" in t["title"] for t in plan), "an uncertain requirement is never presented as a must-do")
    summary = summarize(RESTAURANT, assessment_of(uncertain), [], [], TODAY)
    check(summary["documents_total"] == 0 and summary["deadlines"] == [] and summary["requirements_by_status"]["Mandatory"] == 0,
          "the dashboard works with no documents and no mandatory items")
    check("optional" in records.documents_reply(Context(business=RESTAURANT)).text.lower(), "with no documents the assistant says uploading is optional")


# ---------------------------------------------------------------- 4. API and database errors
def test_api_errors() -> None:
    import core.database as dbm
    from core.auth import AuthError, authenticate

    original_fn = dbm.get_settings
    real = original_fn()

    def point_to(url: str) -> None:
        dbm.get_settings = lambda: dataclasses.replace(real, database_url=url)
        dbm.get_engine.cache_clear()
        dbm._session_factory.cache_clear()

    def message_of(fn) -> str:
        try:
            fn()
        except AuthError as err:
            return " ".join(err.messages)
        return ""

    try:
        point_to("")
        check(dbm.check_connection() == "not_configured", "a missing DATABASE_URL is reported, not crashed on")
        check(bool(message_of(lambda: authenticate(f"user@{DOMAIN}", "Kitchen2026"))), "login without a database gives a plain message")
        point_to("postgresql://user:your-password@127.0.0.1:1/db")
        check(dbm.check_connection() == "error", "an unreachable database is reported, not crashed on")
        text = message_of(lambda: authenticate(f"user@{DOMAIN}", "Kitchen2026"))
        check(bool(text) and "127.0.0.1" not in text and "your-password" not in text, "login errors never reveal connection details")
    finally:
        dbm.get_settings = original_fn
        dbm.get_engine.cache_clear()
        dbm._session_factory.cache_clear()


def live_api_error() -> None:
    import rag.answer as answer_module

    original_fn = answer_module.get_settings
    real = original_fn()
    answer_module.get_settings = lambda: dataclasses.replace(real, groq_api_key="gsk_invalid_key_for_test")
    try:
        result = answer_module.ask("What are the requirements for a food business licence?")
    finally:
        answer_module.get_settings = original_fn
    check(result.status in ("llm_error", "no_source", "kb_empty"), f"an invalid Groq key is handled ({result.status})")
    if result.status == "llm_error":
        check(bool(result.sources) and "Traceback" not in result.text, "with an invalid key the sources are still shown, with no traceback")


# ---------------------------------------------------------------- 5. registration, login, profile, persistence
def test_accounts_and_profile() -> None:
    import core.auth as auth

    if hasattr(auth, "_new_client"):
        print("SKIP: this project uses Supabase Auth, so the password-lockout checks do not apply.")
        return
    from sqlalchemy import delete

    import core.database as dbm
    from core.business_service import load_business, save_business
    from core.database import get_session
    from db import crud
    from db.models import User

    if dbm.check_connection() != "connected":
        print("SKIP: database not reachable, account checks not run.")
        return

    def auth_message(fn) -> str:
        try:
            fn()
        except auth.AuthError as err:
            return " ".join(err.messages)
        return ""

    tag = uuid.uuid4().hex[:8]
    email, other, password = f"phase8-{tag}@{DOMAIN}", f"phase8b-{tag}@{DOMAIN}", "Kitchen2026x"
    created: list = []
    try:
        user = auth.register_user("Phase Eight", email, password, password)
        created.append(uuid.UUID(user["id"]))
        check(user["email"] == email, "a new user can register")
        check(bool(auth_message(lambda: auth.register_user("Phase Eight", email, password, password))), "registering the same email again is refused")
        check(auth.authenticate(email, password)["id"] == user["id"], "login with the right password works")
        wrong = auth_message(lambda: auth.authenticate(email, "WrongPass123"))
        unknown = auth_message(lambda: auth.authenticate(f"nobody-{tag}@{DOMAIN}", "WrongPass123"))
        check(wrong == unknown == auth.GENERIC_LOGIN_ERROR, "a wrong password and an unknown email give the same message")
        with get_session() as session:
            stored = crud.get_user_by_email(session, email).password_hash
        check(stored.startswith("$2") and len(stored) == 60 and password not in stored, "the password is stored only as a bcrypt hash")
        for _ in range(auth.MAX_FAILED_ATTEMPTS):
            auth_message(lambda: auth.authenticate(email, "WrongPass123"))
        check(auth_message(lambda: auth.authenticate(email, password)) == auth.LOCKED_ERROR, "repeated wrong passwords lock the account, even for the right password")

        owner = uuid.UUID(user["id"])
        model, errors = validate_all(_draft())
        save_business(owner, model.to_db_fields())
        saved = load_business(owner)
        check(saved["name"] == "Test Cafe" and saved["province"] == "Punjab", "a business profile is saved")
        edited = validate_all(_draft() | {"name": "Edited Cafe", "employee_count": 9})[0]
        save_business(owner, edited.to_db_fields())
        again = load_business(owner)
        check(again["name"] == "Edited Cafe" and again["staff_count"] == 9 and again["id"] == saved["id"], "editing updates the same business")
        with get_session() as session:
            check(crud.count_businesses(session, owner) == 1, "editing never creates a second business")
        dbm.get_engine.cache_clear()
        dbm._session_factory.cache_clear()
        check(load_business(owner)["name"] == "Edited Cafe", "the profile persists across a new database connection (simulated restart)")
        user_b = auth.register_user("Phase Eight B", other, password, password)
        created.append(uuid.UUID(user_b["id"]))
        check(load_business(uuid.UUID(user_b["id"])) is None, "another user cannot see this business")
    finally:
        if created:
            with get_session() as session:
                session.execute(delete(User).where(User.id.in_(created)))  # cascades


if __name__ == "__main__":
    if "--live" in sys.argv:
        live_api_error()
    else:
        test_invalid_inputs()
        test_coverage()
        test_uncertain_and_missing()
        test_api_errors()
        test_accounts_and_profile()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")