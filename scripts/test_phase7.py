"""Checks Phase 7: dashboard figures, assistant routing and answers, and user isolation.

  python -m scripts.test_phase7           offline checks (no Groq key needed)
  python -m scripts.test_phase7 --live    real Groq + your knowledge base, a few sample questions
"""
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import assistant.engine as engine
from agents.schemas import STATUS_MANDATORY, profile_fields
from assistant import records
from assistant.intents import classify, match_requirements, task_filter
from assistant.models import Context
from core.dashboard_service import summarize
from documents.dates import fmt
from rag.retrieve import RetrievalResult, RetrievedChunk
from scripts.test_planning import RESTAURANT, assessment_of, sample_reqs
from scripts.test_planning import src as sample_src

FAILURES: list[str] = []
TODAY = date.today()
NOW = datetime.now(timezone.utc)
LIC_NAME = "Hold a food business licence"
TAX_NAME = "Register for sales tax on services"


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


def mk_task(title, priority="medium", status="pending", **kw) -> dict:
    base = {"id": str(uuid.uuid4()), "title": title, "description": "", "priority": priority,
            "priority_reason": "A cited official source states this as a legal duty." if priority == "high" else "Check this first.",
            "status": status, "kind": "requirement", "area": "Area", "related_requirement": title, "department": "PFA",
            "applicability": STATUS_MANDATORY, "required_documents": [], "sources": [sample_src()], "due_date": None,
            "due_date_evidence": "", "reminder_date": None, "needs_review": False, "review_reason": "", "notes": "",
            "is_current": True, "created_at": NOW, "completed_at": None}
    return base | kw


def mk_doc(name, status="reviewed", dtype="food_licence", expiry=None, days_ago=2) -> dict:
    return {"id": str(uuid.uuid4()), "filename": name, "file_type": "pdf", "document_type": dtype, "expiry_date": expiry,
            "review_status": status, "review_summary": "Review summary.", "review": {},
            "uploaded_at": NOW - timedelta(days=days_ago)}


def mk_assessment(profile=RESTAURANT, days_ago=3) -> dict:
    return assessment_of(sample_reqs(), profile) | {"created_at": NOW - timedelta(days=days_ago),
                                                    "missing_info": ["Annual turnover"], "notes": [], "model_name": "t"}


def sample_tasks() -> list:
    return [
        mk_task("Meet this requirement: " + LIC_NAME, "high", "pending", related_requirement=LIC_NAME),
        mk_task("Meet this requirement: Another duty", "high", "completed", completed_at=NOW - timedelta(days=1)),
        mk_task("Check whether this applies to you: Register for sales tax", "medium", "in_progress", related_requirement=TAX_NAME),
        mk_task("Confirm with the authority: Environmental permission", "medium", "under_review", reminder_date=TODAY + timedelta(days=5)),
        mk_task("Review this document manually: scan.png", "low", "pending", kind="document"),
        mk_task("Check the filing", "medium", "pending", due_date=TODAY + timedelta(days=10), due_date_evidence='"on or before" (Sample source)'),
        mk_task("Old task", "medium", "pending", is_current=False),
    ]


def sample_docs() -> list:
    return [mk_doc("a.pdf", "reviewed", days_ago=5), mk_doc("b.pdf", "needs_review", days_ago=4),
            mk_doc("c.pdf", "possibly_expired", expiry=TODAY - timedelta(days=30), days_ago=2)]


def sample_ctx() -> Context:
    return Context(business=RESTAURANT, assessment=mk_assessment(), tasks=[t for t in sample_tasks() if t["is_current"]],
                   documents=sample_docs(), today=TODAY)


# ---------------------------------------------------------------- 1. question routing
def test_intents() -> None:
    cases = [
        ("What licences may my restaurant require?", "regulatory"),
        ("Which documents are required for food business licensing?", "regulatory"),
        ("Why does this requirement apply to my business?", "why"),
        ("What should I complete next?", "tasks"),
        ("Which of my compliance tasks are still pending?", "tasks"),
        ("What are my upcoming deadlines?", "tasks"),
        ("Am I compliant?", "verdict"), ("Is my licence valid?", "verdict"), ("Will I be fined?", "verdict"),
        ("hello", "greeting"), ("What can you help me with?", "greeting"),
        ("Which of my documents are expired?", "documents_status"),
        ("What tasks does the Food Authority require?", "regulatory"),
        ("What is the deadline for filing sales tax returns?", "regulatory"),
        ("Which documents are required for my licence application?", "regulatory"),
    ]
    for question, expected in cases:
        check(classify(question) == expected, f"'{question}' is routed as {expected} (got {classify(question)})")
    filters = {"Which of my compliance tasks are still pending?": "pending", "What should I complete next?": "next",
               "What are my upcoming deadlines?": "deadlines", "How many tasks are completed?": "progress",
               "Which tasks are under review?": "review", "Which tasks are in progress?": "in_progress"}
    for question, expected in filters.items():
        check(task_filter(question) == expected, f"task question '{question}' -> {expected}")

    reqs = sample_reqs()
    top = match_requirements("What licences may my restaurant require?", reqs)
    check(top and top[0][1]["requirement_name"] == LIC_NAME, "a licence question matches the licence requirement")
    check(match_requirements("sales tax", reqs)[0][1]["requirement_name"] == TAX_NAME, "a tax question matches the tax requirement")
    check(match_requirements("Who won the cricket world cup?", reqs) == [], "an unrelated question matches nothing")


# ---------------------------------------------------------------- 2. dashboard figures
def test_dashboard() -> None:
    s = summarize(RESTAURANT, mk_assessment(), sample_tasks(), sample_docs(), TODAY)
    check(s["requirements_total"] == 7 and s["requirements_by_status"]["Mandatory"] == 1
          and s["requirements_by_status"]["Needs Verification"] == 3, "requirement totals come from the assessment")
    check(s["tasks_total"] == 6, "tasks no longer in the plan are not counted")
    check((s["completed"], s["pending"], s["in_progress"], s["under_review"]) == (1, 3, 1, 1), "task counts per status")
    check(len(s["action_required"]) == 1 and s["action_required"][0]["title"].endswith(LIC_NAME), "action required = open High priority tasks")
    check(s["completion_pct"] == 17, "completion percentage is computed")
    check(len(s["deadlines"]) == 1 and s["deadlines"][0]["days_left"] == 10, "an official deadline is listed with days left")
    check(len(s["reminders"]) == 1, "the user's own reminder is listed separately")
    check(s["documents_total"] == 3 and s["documents_attention"] == 2, "documents needing attention are counted")
    check([a["what"] for a in s["activity"][:3]] == ["Task completed", "Document uploaded", "Compliance assessment run"],
          "recent activity is newest first")
    check(s["next_step"]["page"] == "action_plan" and "high-priority" in s["next_step"]["message"], "the next step points to open high-priority tasks")

    done = summarize(RESTAURANT, mk_assessment(), [mk_task("x", "high", "completed")], [], TODAY)
    check(done["completed"] == 1 and done["pending"] == 0 and done["completion_pct"] == 100 and done["next_step"]["page"] == "ai_assistant",
          "different records give different numbers (nothing is hardcoded)")
    new = summarize(None, None, [], [], TODAY)
    check(not new["has_business"] and new["next_step"]["page"] == "business_profile" and not any(d for _, d in new["setup_steps"]),
          "a new user sees an empty setup checklist")
    check(summarize(RESTAURANT, None, [], [], TODAY)["next_step"]["page"] == "compliance_assessment", "profile saved -> run the assessment")
    check(summarize(RESTAURANT, mk_assessment(), [], [], TODAY)["next_step"]["page"] == "action_plan", "assessment done -> generate the plan")
    stale = summarize(RESTAURANT, mk_assessment(profile=RESTAURANT | {"city": "Multan"}), sample_tasks(), [], TODAY)
    check(stale["stale"] and stale["next_step"]["page"] == "compliance_assessment", "a changed profile is detected")


# ---------------------------------------------------------------- 3. answers from the user's own records
def test_records() -> None:
    ctx = sample_ctx()
    r = records.task_reply(ctx, "Which of my compliance tasks are still pending?")
    check("3 pending" in r.text and LIC_NAME in r.text and "Another duty" not in r.text, "pending tasks are listed from the database, completed ones are not")
    check(r.status == "from_records" and r.sources and r.sources[0]["label"] == "S1", "task answers carry their official source")
    r = records.task_reply(ctx, "What should I complete next?")
    check(r.text.index(LIC_NAME) < r.text.index("Register for sales tax"), "next steps are ordered by priority")
    check("legal duty" in r.text, "the reason for the priority is shown")
    r = records.task_reply(ctx, "What are my upcoming deadlines?")
    check(fmt(TODAY + timedelta(days=10)) in r.text and "not official deadlines" in r.text, "official deadlines and the user's reminders are kept apart")
    no_due = Context(business=RESTAURANT, assessment=mk_assessment(), tasks=[mk_task("x")], today=TODAY)
    check("official due date" in records.task_reply(no_due, "What are my upcoming deadlines?").text, "with no official deadline the answer says so")
    check("1 of 6" in records.task_reply(ctx, "How many tasks are completed?").text, "progress is computed from the records")
    check("Confirm with the authority" in records.task_reply(ctx, "Which tasks are under review?").text, "under-review tasks are listed")
    check(records.task_reply(Context(), "What are my tasks?").actions[0][1] == "business_profile", "no profile -> asks for the profile")
    check(records.task_reply(Context(business=RESTAURANT), "What are my tasks?").actions[0][1] == "compliance_assessment", "no assessment -> asks for the assessment")
    check(records.task_reply(Context(business=RESTAURANT, assessment=mk_assessment()), "What are my tasks?").actions[0][1] == "action_plan", "no plan -> offers to generate it")

    r = records.why_reply(ctx, "Why does the licence requirement apply to my business?", "")
    check("**Mandatory**" in r.text and "must hold a licence" in r.text and "[S1]" not in r.text, "'why' uses the stored explanation, without citation tags")
    check("Licence application" in r.text and r.sources and r.sources[0]["cited"] and r.focus == LIC_NAME, "documents, source and focus are included")
    check(records.why_reply(ctx, "Why does this requirement apply to my business?", LIC_NAME).focus == LIC_NAME, "'this requirement' uses the requirement just discussed")
    asked = records.why_reply(ctx, "Why does this requirement apply to my business?", "")
    check(asked.status == "needs_info" and LIC_NAME in asked.text and asked.follow_ups, "an unclear 'this requirement' asks which one")
    check(records.why_reply(Context(business=RESTAURANT), "Why does this apply?", "").actions[0][1] == "compliance_assessment", "'why' without an assessment asks for one")
    check(records.why_reply(ctx, "Why does environmental permission apply?", "").status == "needs_verification", "an uncertain requirement is reported as Needs Verification")

    r = records.documents_reply(ctx)
    check(r.text.index("c.pdf") < r.text.index("a.pdf") and "Possibly expired" in r.text, "documents needing attention are listed first")
    check("not uploaded" in records.documents_reply(Context(business=RESTAURANT)).text, "no documents -> says uploading is optional")
    v = records.verdict_reply(ctx)
    check(v.status == "declined" and "authority" in v.text and "you are compliant" not in v.text.lower(), "a compliance verdict is declined")
    check(records.greeting_reply(ctx).follow_ups, "the greeting suggests questions")
    check("What can you help me with?" in records.suggested_questions(Context()), "a brand new user gets starter questions")
    check("What should I complete next?" in records.suggested_questions(ctx), "suggestions adapt to the user's records")


# ---------------------------------------------------------------- 4. regulatory answers (RAG) with fakes
def chunk(text: str, idx: int = 1) -> RetrievedChunk:
    meta = {"doc_id": "d1", "chunk_index": idx, "title": "Sample Pure Food Rules (test data)", "department": "PFA", "jurisdiction": "Punjab",
            "source_url": "https://example.org/doc", "page": 7, "publication_date": "Not provided", "effective_date": "Not provided",
            "verification_date": "2026-01-01", "version": "Not provided"}
    return RetrievedChunk(text=text, distance=0.3, metadata=meta)


def install(reply="", configured=True, error=None, retrieval="ok") -> list:
    calls: list = []

    def fake_retrieve(query, top_k=5, **kw):
        if retrieval == "kb_empty":
            return RetrievalResult("kb_empty", [])
        if any(w in query.lower() for w in ("licen", "document")):
            return RetrievalResult("ok", [chunk("A food business shall hold a licence from the Food Authority.")], 0.3)
        return RetrievalResult("no_source", [], 0.9)

    def fake_llm(system, human):
        calls.append(human)
        if error:
            raise error
        return reply

    engine.retrieve, engine._ask_llm, engine._llm_configured = fake_retrieve, fake_llm, (lambda: configured)
    return calls


def test_engine() -> None:
    biz = RESTAURANT | {"address": "Secret Road 99"}
    ctx = Context(business=biz, assessment=mk_assessment(), tasks=[t for t in sample_tasks() if t["is_current"]], today=TODAY)
    q = "What licences may my restaurant require?"

    calls = install("A food business may need a licence [S1]. To be more precise, I would need to know: whether you sell packaged food.")
    r = engine.answer(q, ctx, history=[{"role": "user", "content": "earlier question about hygiene"}])
    check(r.status == "answered" and r.sources[0]["cited"] and r.sources[0]["label"] == "S1" and r.sources[0]["department"] == "PFA",
          "a grounded answer is cited, with sources taken from stored metadata")
    check(len(calls) == 1 and "Category: Restaurant" in calls[0] and "shall hold a licence" in calls[0], "the model sees the profile and the retrieved passages")
    check("Secret Road 99" not in calls[0] and "Sample Restaurant" not in calls[0], "the business name and address are not sent to the model")
    check("earlier question about hygiene" in calls[0], "earlier questions are used as context")
    check("**From your assessment:**" in r.text and "Licence application" in r.text, "the answer shows related items from the user's assessment")
    check("Related tasks in your action plan" in r.text and "Annual turnover" in r.text, "related tasks and missing details are connected")

    install("A food business may need a licence.")
    r = engine.answer(q, ctx)
    check(r.status == "needs_verification" and "Needs Verification" in r.text, "an answer without a citation becomes Needs Verification")
    install("Needs Verification: the passages do not say.")
    check(engine.answer(q, ctx).status == "needs_verification", "a 'Needs Verification' answer is kept as such")
    install("The fee is 9999 rupees [S1].")
    r = engine.answer(q, ctx)
    check(r.status == "needs_verification" and any("9999" in n for n in r.notes), "a figure that is not in the sources is flagged")
    install("Your restaurant is compliant with the rules [S1].")
    check(any("cannot confirm" in n for n in engine.answer(q, ctx).notes), "a claim of compliance is flagged")

    calls = install("unused")
    r = engine.answer("Who won the cricket world cup?", ctx)
    check(r.status == "no_source" and not r.sources and "Needs Verification" in r.text and not calls, "no relevant source: Needs Verification and no AI call")
    calls = install("unused", retrieval="kb_empty")
    check(engine.answer(q, ctx).status == "kb_empty" and not calls, "an empty knowledge base is reported without an AI call")
    calls = install("unused", configured=False)
    r = engine.answer(q, ctx)
    check(r.status == "llm_unavailable" and r.sources and not calls, "without a Groq key the passages are still shown")
    install(error=RuntimeError("simulated"))
    r = engine.answer(q, ctx)
    check(r.status == "llm_error" and r.sources, "when the AI fails, the sources are still shown, with no traceback")

    calls = install("unused")
    r = engine.answer(q, Context())
    check(any("Business Profile" in n for n in r.notes) and r.actions[0][1] == "business_profile" and "Not provided yet" in calls[0],
          "without a profile the answer is general and asks for the profile")
    calls = install("unused")
    engine.answer("Why does the licence requirement apply?", ctx)
    engine.answer("Which of my compliance tasks are still pending?", ctx)
    engine.answer("Am I compliant?", ctx)
    check(not calls, "questions about the user's own records, and verdicts, never call the AI")
    check(engine.answer("   ", ctx).status == "needs_info", "an empty question is rejected politely")


# ---------------------------------------------------------------- 5. database, whole workflow, user isolation
def test_database() -> None:
    from sqlalchemy import delete
    from sqlalchemy.exc import SQLAlchemyError

    from assistant.models import load_context
    from core import dashboard_service, document_service, plan_service
    from core.database import DatabaseNotConfigured, get_session
    from db import crud
    from db.models import User
    from scripts.test_documents import licence_text, make_pdf

    biz = {"name": "Test Cafe", "business_type": "restaurant", "business_structure": "sole_proprietorship", "province": "Punjab",
           "city": "Lahore", "address": "Test Road 1", "staff_count": 5, "operating_status": "operating",
           "details": {"service_modes": ["dine_in"], "sells_packaged_food": False, "existing_licences": ""}}
    tag = uuid.uuid4().hex[:8]
    try:
        with get_session() as s:
            a = User(email=f"a-{tag}@phase7-test.invalid", full_name="A", password_hash="not-a-real-hash")
            b = User(email=f"b-{tag}@phase7-test.invalid", full_name="B", password_hash="not-a-real-hash")
            s.add_all([a, b])
            s.flush()
            a_id, b_id = a.id, b.id
            biz_id = crud.create_business(s, a_id, biz).id
            crud.create_assessment(s, a_id, biz_id, {"status": "completed", "model_name": "t", "profile_snapshot": profile_fields(biz),
                                                     "missing_info": ["Annual turnover"], "notes": []}, sample_reqs())
    except (DatabaseNotConfigured, SQLAlchemyError) as exc:
        print(f"SKIP: database not reachable ({type(exc).__name__}).")
        return

    try:
        plan_service.generate_plan(a_id, use_ai=False, today=TODAY)
        tasks = plan_service.load_plan(a_id, str(biz_id))
        plan_service.set_task_status(a_id, uuid.UUID(tasks[0]["id"]), "completed")
        plan_service.set_task_status(a_id, uuid.UUID(tasks[1]["id"]), "in_progress")
        pdf = make_pdf(licence_text(TODAY - timedelta(days=50), TODAY + timedelta(days=300)).splitlines())
        document_service.upload_document(a_id, str(biz_id), "sample licence.pdf", pdf, use_ai=False)

        s = dashboard_service.load_dashboard(a_id)["summary"]
        check(s["requirements_total"] == 7 and s["tasks_total"] == 4, "the dashboard reads the real assessment and plan")
        check((s["completed"], s["in_progress"], s["pending"]) == (1, 1, 2), "task statuses set in the Action Plan appear on the dashboard")
        check(s["documents_total"] == 1 and not s["stale"], "uploaded documents appear on the dashboard")
        check({"Compliance assessment run", "Task completed", "Document uploaded"} <= {x["what"] for x in s["activity"]},
              "recent activity shows the assessment, the completed task and the upload")

        ctx = load_context(a_id)
        check(ctx.business["name"] == "Test Cafe" and len(ctx.tasks) == 4, "the assistant loads the same records")
        check("2 pending" in engine.answer("Which of my compliance tasks are still pending?", ctx).text, "the assistant agrees with the dashboard about pending tasks")
        check("sample licence.pdf" in engine.answer("Which of my documents need attention?", ctx).text, "the assistant knows the uploaded document")

        sb = dashboard_service.load_dashboard(b_id)
        check(sb["business"] is None and sb["summary"]["tasks_total"] == 0 and not sb["summary"]["has_business"], "another user's dashboard is empty")
        ctx_b = load_context(b_id)
        r = engine.answer("Which of my compliance tasks are still pending?", ctx_b)
        check(ctx_b.business is None and not ctx_b.tasks and "Test Cafe" not in r.text
              and not any(t["title"] in r.text for t in tasks), "another user's assistant sees none of my records")
        check(plan_service.load_plan(b_id, str(biz_id)) == [], "another user cannot load my tasks")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades


# ---------------------------------------------------------------- live
def run_live() -> None:
    ctx = Context(business=RESTAURANT)
    for question in ["What licences may my restaurant require?", "Which documents are required for food business licensing?",
                     "Who won the cricket world cup?"]:
        reply = engine.answer(question, ctx)
        print(f"\nQ: {question}\n[{reply.status}]\n{reply.text}")
        for s in reply.sources:
            print(f"  [{s['label']}] ({'cited' if s['cited'] else 'retrieved'}) {s['title']} | {s['department']} | page {s['page']}")
        for note in reply.notes:
            print("  note:", note)
        if question.startswith("Who won"):
            check(reply.status == "no_source", "an off-topic question finds no source")
    print("\nPlease compare each cited passage with the PDF page. The page and passage must support the claim.")


if __name__ == "__main__":
    if "--live" in sys.argv:
        run_live()
    else:
        test_intents()
        test_dashboard()
        test_records()
        test_engine()
        test_database()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")