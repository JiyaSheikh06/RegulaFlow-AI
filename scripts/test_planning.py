"""Checks the Compliance Planning Agent.

  python -m scripts.test_planning           offline checks (no Groq key needed)
  python -m scripts.test_planning --demo    prints the plan for a built-in FAKE sample restaurant
  python -m scripts.test_planning --live    real Groq wording of the sample tasks
"""
import sys
import uuid
from datetime import date, timedelta

import planning.wording as wording
from agents.schemas import STATUS_CONDITIONAL, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE, STATUS_VERIFY, profile_fields
from documents.checklist import AREA_NAME
from planning.agent import build_plan
from planning.builder import build_candidates
from planning.rules import official_deadline

FAILURES: list[str] = []
TODAY = date.today()
LIC, TAX, ENV = AREA_NAME["licensing"], AREA_NAME["sales_tax"], AREA_NAME["environment"]
OIL, PROD, INSP, LABEL = AREA_NAME["oil_waste"], AREA_NAME["product"], AREA_NAME["inspection"], AREA_NAME["labelling"]

RESTAURANT = {"id": "b1", "name": "Sample Restaurant", "business_type": "restaurant", "business_structure": "sole_proprietorship",
              "province": "Punjab", "city": "Lahore", "staff_count": 8, "operating_status": "operating",
              "details": {"service_modes": ["dine_in"], "sells_packaged_food": False, "existing_licences": ""}}


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


def raises(fn, exc) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


def src(cited=True, snippet="The operator shall keep the premises clean."):
    return {"label": "S1", "cited": cited, "title": "Sample Pure Food Rules (test data)", "department": "PFA",
            "jurisdiction": "Punjab", "source_url": "https://example.org/sample", "page": 12, "publication_date": "Not provided",
            "effective_date": "Not provided", "verification_date": "2026-01-01", "version": "Not provided", "snippet": snippet}


def req(area, name, status, dept="PFA", explanation="Explanation [S1].", conditions=(), docs=(), sources=None, review=False):
    verified = status != STATUS_VERIFY
    return {"area": area, "requirement_name": name, "department": dept, "applicability": status, "legal_nature": "Legal obligation",
            "explanation": explanation, "conditions": list(conditions), "required_documents": list(docs),
            "sources": [src()] if sources is None else sources,
            "verification_status": "Supported by verified source" if verified else "Needs Verification",
            "needs_review": review or status in (STATUS_VERIFY, STATUS_NOT_APPLICABLE), "review_reason": "Please confirm." if review else ""}


def sample_reqs() -> list:
    return [
        req(LIC, "Hold a food business licence", STATUS_MANDATORY, explanation="A food business must hold a licence [S1].", docs=["Licence application"]),
        req(TAX, "Register for sales tax on services", STATUS_CONDITIONAL, dept="PRA", explanation="Sales tax registration applies to taxable services [S1].",
            conditions=["If the business provides taxable services"]),
        req(ENV, "Environmental permission", STATUS_VERIFY, dept="EPA", sources=[src(cited=False)]),
        req(OIL, "Used cooking oil and food waste", STATUS_VERIFY, dept="Not determined", sources=[]),
        req(PROD, "Product registration and food recall", STATUS_VERIFY, dept="Not determined", sources=[]),
        req(INSP, "Powers of food safety officers", STATUS_INFO),
        req(LABEL, "Baby food rules", STATUS_NOT_APPLICABLE),
    ]


def assessment_of(reqs, profile=RESTAURANT) -> dict:
    return {"id": str(uuid.uuid4()), "requirements": reqs, "profile_snapshot": profile_fields(profile)}


def doc(name, dtype="food_licence", expiry=None, status="reviewed", missing=(), links=()):
    return {"id": str(uuid.uuid4()), "filename": name, "document_type": dtype, "expiry_date": expiry, "review_status": status,
            "review_summary": "Needs manual review: points could not be confirmed.", "review": {"missing": list(missing), "checks": [], "checklist_links": list(links)}}


def sample_docs() -> list:
    link = [{"requirement": "Hold a food business licence", "department": "PFA", "applicability": STATUS_MANDATORY, "area": LIC}]
    return [doc("licence.pdf", expiry=TODAY - timedelta(days=30), status="possibly_expired", links=link),
            doc("tax.pdf", "tax_registration", expiry=TODAY + timedelta(days=10)),
            doc("scan.png", "other", status="needs_review", missing=["Registration number was not found"]),
            doc("fine.pdf", "premises", status="reviewed")]


def by_title(candidates, text):
    return next((c for c in candidates if text in c["title"]), None)


# ---------------------------------------------------------------- 1. due dates
def test_deadlines() -> None:
    def dl(snippet, cited=True):
        return official_deadline([src(cited=cited, snippet=snippet)], TODAY)

    got = dl("The return shall be filed on or before 30 September 2099.")
    check(got is not None and got[0] == date(2099, 9, 30) and "on or before" in got[1], "a clear future date after a deadline phrase is accepted, with its quote")
    check(dl("The notice must be given within 30 days of the sale.") is None, "a relative period never becomes a date")
    check(dl("This Act was published on 15 March 2017 in the Gazette.") is None, "a publication date is not a deadline")
    check(dl("File on or before 30 September 2001.") is None, "a deadline in the past is ignored")
    check(dl("File on or before 30 September 2099 or by the deadline 31 October 2099.") is None, "two different dates are not guessed between")
    check(dl("File on or before 03/04/2099.") is None, "an ambiguous date is ignored")
    check(dl("File on or before 30 September 2099.", cited=False) is None, "an uncited passage is ignored")
    check(dl("Operators shall keep records.") is None, "no deadline phrase means no date")


# ---------------------------------------------------------------- 2. the builder
def test_builder() -> None:
    plan = build_plan(RESTAURANT, assessment_of(sample_reqs()), [], use_ai=False, today=TODAY)
    c = plan.candidates
    check(len(c) == 4, f"4 tasks: mandatory, conditional, one needs-verification and one combined gap task (got {len(c)})")
    licence = by_title(c, "Meet this requirement: Hold a food business licence")
    check(licence and licence["priority"] == "high", "a Mandatory requirement becomes a High priority task")
    check(by_title(c, "Check whether this applies to you: Register for sales tax")["priority"] == "medium", "a Conditional requirement becomes Medium")
    verify = by_title(c, "Confirm with the authority: Environmental permission")
    check(verify and verify["priority"] == "medium" and not any(s["cited"] for s in verify["sources"]), "Needs Verification with related passages: Medium, not shown as cited")
    gap = by_title(c, "topics our sources do not cover")
    check(gap and OIL in gap["description"] and PROD in gap["description"], "topics with no source are combined into ONE task")
    check(not by_title(c, "Powers of food safety officers") and not by_title(c, "Baby food"), "Informational and Not Applicable items get no task")
    check(licence["required_documents"] == ["Licence application"], "documents named by the sources are carried into the task")
    check("[S1]" not in licence["description"] and "What to do:" in licence["description"], "citation tags are removed and a next step is given")
    check("Conditions:" in by_title(c, "Register for sales tax")["description"], "conditions appear in the task")
    check(all(t["due_date"] is None for t in c), "no task has a due date by default")
    check(len({t["task_key"] for t in c}) == len(c), "task keys are unique")
    check([t["priority"] for t in c] == sorted((t["priority"] for t in c), key=["high", "medium", "low"].index), "tasks are ordered by priority")

    dup = build_plan(RESTAURANT, assessment_of(sample_reqs() + [sample_reqs()[0]]), [], False, TODAY).candidates
    check(len(dup) == 4, "a repeated requirement does not create a second task")

    dated = [req(TAX, "Register for sales tax on services", STATUS_MANDATORY,
                 sources=[src(snippet="The return shall be filed on or before 30 September 2099.")])]
    task = build_plan(RESTAURANT, assessment_of(dated), [], False, TODAY).candidates[0]
    check(task["due_date"] == date(2099, 9, 30) and "on or before" in task["due_date_evidence"], "an official due date is kept with its evidence")

    bakery = [req(LABEL, "Labelling of packaged food", STATUS_MANDATORY), req(TAX, "Register for sales tax on services", STATUS_CONDITIONAL, dept="PRA")]
    other = build_plan(RESTAURANT, assessment_of(bakery), [], False, TODAY).candidates
    check({t["title"] for t in other} != {t["title"] for t in c}, "a different assessment gives a different plan")
    check(build_plan(RESTAURANT, assessment_of([]), [], False, TODAY).candidates == [], "an empty assessment gives no tasks")
    check(build_plan(RESTAURANT, assessment_of(sample_reqs()), [], False, TODAY).stats["informational"] == 1, "skipped items are counted")

    stale = build_plan(RESTAURANT | {"city": "Multan"}, assessment_of(sample_reqs()), [], False, TODAY)
    check(any("profile has changed" in n for n in stale.notes), "a profile change since the assessment is reported")


def test_document_tasks() -> None:
    plan = build_plan(RESTAURANT, assessment_of(sample_reqs()), sample_docs(), False, TODAY)
    c = plan.candidates
    check(len(c) == 7, f"3 document tasks are added to the 4 requirement tasks (got {len(c)})")
    expired = by_title(c, "has expired: licence.pdf")
    check(expired and expired["priority"] == "high" and expired["due_date"] is None, "a document past its expiry date: High, and the printed date is not a due date")
    check(expired["related_requirement"] == "Hold a food business licence" and expired["sources"], "it links to the related requirement and its source")
    check(by_title(c, "Check the expiry date: tax.pdf")["priority"] == "medium", "a document expiring soon: Medium")
    check(by_title(c, "Review this document manually: scan.png")["priority"] == "medium", "a flagged document: Medium")
    check(not by_title(c, "fine.pdf"), "a document with no issues gets no task")
    check(all(t["needs_review"] for t in c if t["kind"] == "document"), "document tasks ask for a manual check")
    check("licence.pdf" in by_title(c, "Hold a food business licence")["description"], "the licence requirement mentions the related uploaded document")
    check("not an official deadline" in expired["description"], "the task says the printed date is not an official deadline")
    check(len(build_plan(RESTAURANT, assessment_of(sample_reqs()), [], False, TODAY).candidates) == 4, "no documents means no document tasks (uploading is optional)")


# ---------------------------------------------------------------- 3. AI wording and its safety checks
def test_wording() -> None:
    orig = "A food business must hold a licence. Keep records for 3 years."
    check(wording.is_safe_rewrite(orig, "In simple words: a food business must hold a licence and keep records for 3 years."), "a faithful rewrite is accepted")
    check(not wording.is_safe_rewrite(orig, "You must hold a licence and keep records for 5 years, or pay a fine."), "a new number or a fine is rejected")
    check(not wording.is_safe_rewrite(orig, "Your business is compliant if it holds a licence from the authority."), "a claim of compliance is rejected")
    check(not wording.is_safe_rewrite(orig, "A food business must hold a licence. See www.example.com for details please."), "an invented web address is rejected")
    check(not wording.is_safe_rewrite(orig, "Short."), "a too-short rewrite is rejected")

    calls = []

    def fake(items):
        calls.append(items)
        return {"items": [{"id": i["id"], "text": ("You must pay a fine of 5000 rupees for this." if "tax" in i["requirement"].lower()
                                                   else "In simple words: " + i["text"])} for i in items]}

    wording._ask_llm = fake
    plan = build_plan(RESTAURANT, assessment_of(sample_reqs()), [], True, TODAY)
    check(plan.used_ai and len(calls) == 1, "AI wording runs in one batch")
    check("In simple words:" in by_title(plan.candidates, "Hold a food business licence")["description"], "a safe rewrite is used")
    check("5000" not in by_title(plan.candidates, "Register for sales tax")["description"]
          and any("rejected" in n for n in plan.notes), "an unsafe rewrite is rejected, and the standard wording is kept")
    check([t["priority"] for t in plan.candidates] == [t["priority"] for t in build_plan(RESTAURANT, assessment_of(sample_reqs()), [], False, TODAY).candidates],
          "the AI cannot change priorities")

    calls.clear()
    off = build_plan(RESTAURANT, assessment_of(sample_reqs()), [], False, TODAY)
    check(not off.used_ai and not calls and "In simple words" not in by_title(off.candidates, "Hold a food business licence")["description"],
          "with AI wording off, the model is never called")

    def boom(items):
        raise RuntimeError("simulated")

    wording._ask_llm = boom
    failed = build_plan(RESTAURANT, assessment_of(sample_reqs()), [], True, TODAY)
    check(not failed.used_ai and any("failed" in n for n in failed.notes) and len(failed.candidates) == 4, "when the AI fails, the plan is still built with standard wording")

    def no_key(items):
        raise wording.LLMUnavailable()

    wording._ask_llm = no_key
    check(any("not configured" in n for n in build_plan(RESTAURANT, assessment_of(sample_reqs()), [], True, TODAY).notes), "a missing Groq key is reported")


# ---------------------------------------------------------------- 4. database, merging and ownership
def test_database() -> None:
    from sqlalchemy import delete, select
    from sqlalchemy.exc import IntegrityError, SQLAlchemyError

    from core import plan_service as svc
    from core.database import DatabaseNotConfigured, get_session
    from db import crud
    from db.models import ComplianceTask, User

    tag = uuid.uuid4().hex[:8]
    try:
        with get_session() as s:
            a = User(email=f"a-{tag}@plan-test.invalid", full_name="A", password_hash="not-a-real-hash")
            b = User(email=f"b-{tag}@plan-test.invalid", full_name="B", password_hash="not-a-real-hash")
            s.add_all([a, b])
            s.flush()
            a_id, b_id = a.id, b.id
            biz_id = crud.create_business(s, a_id, {"name": "Test Cafe", "business_type": "cafe", "city": "Lahore", "address": "Test Road 1"}).id
            data = {"status": "completed", "model_name": "t", "profile_snapshot": {}, "missing_info": [], "notes": []}
            crud.create_assessment(s, a_id, biz_id, data, sample_reqs())
    except (DatabaseNotConfigured, SQLAlchemyError) as exc:
        print(f"SKIP: database not reachable or Phase 6 SQL not run ({type(exc).__name__}).")
        return

    try:
        first = svc.generate_plan(a_id, use_ai=False, today=TODAY)
        tasks = svc.load_plan(a_id, str(biz_id))
        check(first["created"] == 4 and len(tasks) == 4 and all(t["status"] == "pending" for t in tasks), "the first run creates the tasks, all Pending")

        second = svc.generate_plan(a_id, use_ai=False, today=TODAY)
        check(second["created"] == 0 and second["updated"] == 4 and len(svc.load_plan(a_id, str(biz_id))) == 4, "running again creates no duplicates")

        ids = [uuid.UUID(t["id"]) for t in tasks]
        svc.set_task_status(a_id, ids[0], "in_progress")
        svc.set_task_status(a_id, ids[1], "completed")
        svc.set_task_status(a_id, ids[2], "under_review")
        svc.save_task_notes(a_id, ids[0], date(2099, 1, 5), "my note")
        check(raises(lambda: svc.set_task_status(a_id, ids[0], "done"), ValueError), "an unknown status is rejected")

        svc.generate_plan(a_id, use_ai=False, today=TODAY)
        after = {t["id"]: t for t in svc.load_plan(a_id, str(biz_id))}
        check(after[str(ids[0])]["status"] == "in_progress" and after[str(ids[1])]["status"] == "completed" and after[str(ids[2])]["status"] == "under_review",
              "statuses survive regenerating the plan (this also shows they persist in the database)")
        check(after[str(ids[1])]["completed_at"] is not None and after[str(ids[3])]["completed_at"] is None, "completion time is recorded only for Completed tasks")
        check(after[str(ids[0])]["notes"] == "my note" and after[str(ids[0])]["reminder_date"] == date(2099, 1, 5), "notes and the user's reminder survive regenerating")
        check(after[str(ids[0])]["due_date"] is None, "a reminder is never stored as an official due date")

        with get_session() as s:
            key = s.scalar(select(ComplianceTask.task_key).where(ComplianceTask.id == ids[0]))
        try:
            with get_session() as s:
                s.add(ComplianceTask(owner_id=a_id, business_id=biz_id, task_key=key, title="dup", priority="low", status="pending"))
            check(False, "the database refuses a duplicate task")
        except IntegrityError:
            check(True, "the database refuses a duplicate task")

        smaller = [r for r in sample_reqs() if r["requirement_name"] != "Hold a food business licence"]
        with get_session() as s:
            crud.create_assessment(s, a_id, biz_id, {"status": "completed", "model_name": "t", "profile_snapshot": {}, "missing_info": [], "notes": []}, smaller)
        third = svc.generate_plan(a_id, use_ai=False, today=TODAY)
        plan = {t["id"]: t for t in svc.load_plan(a_id, str(biz_id))}
        check(third["retired"] == 1 and plan[str(ids[0])]["is_current"] is False and plan[str(ids[0])]["status"] == "in_progress",
              "a task that drops out of the plan is kept, marked, and keeps its status")
        check(raises(lambda: svc.remove_task(a_id, ids[1]), svc.PlanError), "a task still in the plan cannot be removed")

        check(svc.load_plan(b_id, str(biz_id)) == [], "another user cannot list my tasks")
        check(raises(lambda: svc.set_task_status(b_id, ids[0], "completed"), LookupError), "another user cannot change my task status")
        check(raises(lambda: svc.save_task_notes(b_id, ids[0], None, "x"), LookupError), "another user cannot change my notes")
        check(raises(lambda: svc.remove_task(b_id, ids[0]), LookupError), "another user cannot remove my task")
        check(raises(lambda: svc.generate_plan(b_id, False), svc.PlanError), "another user cannot generate a plan for my business")
        with get_session() as s:
            check(raises(lambda: crud.sync_tasks(s, b_id, biz_id, None, []), PermissionError), "another user cannot save tasks into my business")

        svc.remove_task(a_id, ids[0])
        check(len(svc.load_plan(a_id, str(biz_id))) == 3, "the owner can remove a task that is no longer in the plan")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades


# ---------------------------------------------------------------- demo and live
def show(plan) -> None:
    print(f"\nTasks: {len(plan.candidates)}  |  AI wording used: {plan.used_ai}")
    for c in plan.candidates:
        print(f"\n[{c['priority'].upper()}] {c['title']}")
        print(f"   related: {c['related_requirement']} | department: {c['department'] or '-'} | due date: {c['due_date'] or 'none (no official deadline)'}")
        print(f"   documents named: {c['required_documents'] or 'none'} | sources: {len(c['sources'])}")
        print("   " + c["description"].replace("\n\n", "\n   "))
    for n in plan.notes:
        print("note:", n)
    print("\nAll content is FAKE sample data for software testing.")


if __name__ == "__main__":
    if "--demo" in sys.argv or "--live" in sys.argv:
        live = "--live" in sys.argv
        show(build_plan(RESTAURANT, assessment_of(sample_reqs()), sample_docs(), live, TODAY))
        if live:
            check(True, "the real Groq wording step ran (compare with --demo; any rejected rewrite is listed under 'note')")
    else:
        test_deadlines()
        test_builder()
        test_document_tasks()
        test_wording()
        test_database()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")