"""Checks the Requirement Discovery Agent.

  python -m scripts.test_requirements           offline checks (no Groq key needed)
  python -m scripts.test_requirements --live    real Groq + your knowledge base, 3 sample profiles
"""
import json
import sys
import uuid
from types import SimpleNamespace

import agents.requirement_agent as agent
from agents.areas import AREAS
from agents.guardrails import build_requirement, parse_labels, unsupported_figures
from agents.schemas import (
    NEEDS_VERIFICATION, STATUS_CONDITIONAL, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE,
    STATUS_VERIFY, VERIFIED, LLMItem,
)
from rag.retrieve import RetrievalResult, RetrievedChunk

FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


def chunk(text: str, idx: int = 1, dept: str = "PFA") -> RetrievedChunk:
    meta = {
        "doc_id": "d1", "chunk_index": idx, "title": "Test Regulations", "department": dept,
        "jurisdiction": "Punjab", "source_url": "https://example.org/doc", "page": 3,
        "publication_date": "Not provided", "effective_date": "Not provided",
        "verification_date": "2026-01-01", "version": "Not provided",
    }
    return RetrievedChunk(text=text, distance=0.3, metadata=meta)


def item(**changes) -> LLMItem:
    base = dict(requirement_name="Test duty", applicability=STATUS_MANDATORY, legal_nature="Legal obligation",
                explanation="A business must do this [S1].", source_labels=["S1"])
    return LLMItem(**(base | changes))


CAFE = {"business_type": "cafe", "business_structure": "sole_proprietorship", "province": "Punjab",
        "city": "Lahore", "staff_count": 4, "operating_status": "operating",
        "details": {"service_modes": ["dine_in"], "sells_packaged_food": False, "existing_licences": ""}}
BAKERY = CAFE | {"business_type": "bakery",
                 "details": {"service_modes": ["takeaway"], "sells_packaged_food": True, "existing_licences": ""}}


# ---------------------------------------------------------------- 1. guardrails
def test_guardrails() -> None:
    chunks = [chunk("The operator shall keep premises clean. The fee is 500 rupees.")]
    r = build_requirement(item(), "Area", chunks)
    check(r.applicability == STATUS_MANDATORY and r.verification_status == VERIFIED and r.department == "PFA",
          "a cited legal obligation is kept, with the department taken from the source")
    r = build_requirement(item(source_labels=[]), "Area", chunks)
    check(r.applicability == STATUS_VERIFY and r.needs_review, "no citation -> Needs Verification + review")
    r = build_requirement(item(source_labels=["S9"]), "Area", chunks)
    check(r.applicability == STATUS_VERIFY, "an invalid source label is ignored")
    r = build_requirement(item(legal_nature="General recommendation"), "Area", chunks)
    check(r.applicability == STATUS_INFO, "a recommendation is never shown as Mandatory")
    r = build_requirement(item(legal_nature="Unclear"), "Area", chunks)
    check(r.applicability == STATUS_VERIFY, "Mandatory without a clear legal duty -> Needs Verification")
    r = build_requirement(item(explanation="You must pay Rs. 9999 [S1]."), "Area", chunks)
    check(r.needs_review and r.verification_status == NEEDS_VERIFICATION, "an invented figure is flagged")
    r = build_requirement(item(explanation="The fee is 500 rupees [S1]."), "Area", chunks)
    check(not r.needs_review, "a figure that IS in the source is accepted")
    r = build_requirement(item(required_documents=["Licence copy"], source_labels=[]), "Area", chunks)
    check(r.required_documents == [], "required documents are dropped when no source is cited")
    r = build_requirement(item(applicability=STATUS_NOT_APPLICABLE), "Area", chunks)
    check(r.needs_review, "Not Applicable is always flagged for human review")
    check(build_requirement(item(requirement_name=""), "Area", chunks) is None, "an item without a name is dropped")
    check(parse_labels(["S1", "[S2]", "s3", "x", "S1"], 2) == [1, 2], "source labels are parsed safely")
    check(unsupported_figures(["fee 500"], "fee is 500 rupees") == [], "figure check ignores matching numbers")
    check(agent._parse_json('Here: {"requirements": []} thanks') == {"requirements": []}, "JSON is recovered from extra text")
    check(agent._parse_json("not json") is None, "unreadable model output is rejected")
    check(LLMItem(applicability="mandatory").applicability == STATUS_MANDATORY
          and LLMItem(applicability="made up").applicability == STATUS_VERIFY,
          "unknown statuses fall back to Needs Verification")


# ---------------------------------------------------------------- 2. profile text
def test_profile_text() -> None:
    a, b = agent.profile_text(CAFE), agent.profile_text(BAKERY)
    check("Category: Cafe" in a and "Category: Bakery" in b, "the category reaches the model prompt")
    check(a != b and "Not provided" not in a.split("Category")[0], "different profiles give different prompts")
    check("Sells packaged food under its own name or label: Yes" in b, "packaged-food answer reaches the prompt")
    check("Test Business Name" not in agent.profile_text(CAFE | {"name": "Test Business Name", "address": "Secret Road 1"}),
          "business name and address are not sent to the model")


# ---------------------------------------------------------------- 3. agent with fakes
def _has_evidence(query: str) -> bool:
    q = query.lower()
    return "hygiene" in q or "cooking oil" in q


def fake_retrieve(query, top_k=4, **kw):
    if _has_evidence(query):
        return RetrievalResult("ok", [chunk(f"Passage about {query}", idx=abs(hash(query)) % 100000)], 0.3)
    return RetrievalResult("no_source", [], 0.9)


def fake_retrieve_none(query, top_k=4, **kw):
    return RetrievalResult("no_source", [], 0.9)


class FakeLLM:
    def __init__(self, fail_first=False, fail_all=False):
        self.calls, self.fail_first, self.fail_all = [], fail_first, fail_all

    def invoke(self, messages):
        human = messages[-1][1]
        self.calls.append(human)
        if self.fail_all or (self.fail_first and len(self.calls) == 1):
            raise RuntimeError("simulated failure")
        area = human.splitlines()[0].replace("AREA: ", "")
        body = {"requirements": [{
            "requirement_name": f"Requirement for {area}",
            "applicability": "Informational" if "Category: Bakery" in human else "Conditionally Applicable",
            "legal_nature": "Legal obligation", "explanation": "Based on the passage [S1].",
            "conditions": ["If it applies"], "required_documents": [], "source_labels": ["S1"],
            "missing_info": ["Annual turnover"], "needs_human_review": False, "review_reason": "",
        }]}
        return SimpleNamespace(content=json.dumps(body))


def _patch(retrieve_fn, llm):
    agent.retrieve, agent._kb_ready, agent.PAUSE_SECONDS = retrieve_fn, (lambda: True), 0
    agent._make_llm = lambda: llm


def test_agent() -> None:
    with_evidence = sum(any(_has_evidence(q) for q in a.queries) for a in AREAS)

    llm = FakeLLM()
    _patch(fake_retrieve, llm)
    ticks = []
    cafe = agent.discover_requirements(CAFE, progress=lambda i, t, n: ticks.append(i))
    check(cafe.status == "completed" and len(ticks) == len(AREAS) + 1, "agent completes and reports progress")
    check(len(llm.calls) == with_evidence, f"the model is called only for areas with evidence ({with_evidence})")
    supported = [r for r in cafe.requirements if r.verification_status == VERIFIED]
    check(len(supported) == with_evidence and all(r.sources and r.sources[0]["cited"] for r in supported),
          "supported requirements all carry a cited source")
    others = [r for r in cafe.requirements if r.verification_status != VERIFIED]
    check(len(others) == len(AREAS) - with_evidence and all(r.applicability == STATUS_VERIFY for r in others),
          "areas without evidence are Needs Verification")
    check("Annual turnover" in cafe.missing_info, "missing information is collected")
    check(any("local city authority" in n for n in cafe.notes), "the local-rules limitation is stated")

    llm_b = FakeLLM()
    _patch(fake_retrieve, llm_b)
    bakery = agent.discover_requirements(BAKERY)
    a_status = {r.requirement_name: r.applicability for r in cafe.requirements if r.verification_status == VERIFIED}
    b_status = {r.requirement_name: r.applicability for r in bakery.requirements if r.verification_status == VERIFIED}
    check(a_status != b_status, "output changes with the business profile")
    check(all("Category: Bakery" in c for c in llm_b.calls), "the bakery profile was what the model saw")

    llm_none = FakeLLM()
    _patch(fake_retrieve_none, llm_none)
    empty = agent.discover_requirements(CAFE)
    check(len(llm_none.calls) == 0, "no evidence anywhere -> the model is never called")
    check(empty.status == "completed" and all(r.applicability == STATUS_VERIFY for r in empty.requirements),
          "no evidence anywhere -> everything is Needs Verification")

    _patch(fake_retrieve, FakeLLM(fail_first=True))
    check(agent.discover_requirements(CAFE).status == "partial", "one failed topic -> partial result")
    _patch(fake_retrieve, FakeLLM(fail_all=True))
    check(agent.discover_requirements(CAFE).status == "llm_error", "all topics failed -> error, nothing saved")

    agent._kb_ready = lambda: False
    check(agent.discover_requirements(CAFE).status == "kb_empty", "empty knowledge base is reported")
    agent._kb_ready = lambda: True

    def unavailable():
        raise agent.LLMUnavailable("no key")

    agent._make_llm = unavailable
    check(agent.discover_requirements(CAFE).status == "llm_unavailable", "missing Groq key is reported")


# ---------------------------------------------------------------- 4. database ownership
def test_ownership() -> None:
    from sqlalchemy import delete
    from sqlalchemy.exc import SQLAlchemyError

    from core.database import DatabaseNotConfigured, get_session
    from db import crud
    from db.models import User

    tag = uuid.uuid4().hex[:8]
    try:
        with get_session() as s:
            a = User(email=f"a-{tag}@assess-test.invalid", full_name="A", password_hash="not-a-real-hash")
            b = User(email=f"b-{tag}@assess-test.invalid", full_name="B", password_hash="not-a-real-hash")
            s.add_all([a, b])
            s.flush()
            a_id, b_id = a.id, b.id
            biz_id = crud.create_business(s, a_id, {"name": "T", "business_type": "cafe", "city": "Lahore",
                                                    "address": "Test Road 1"}).id
    except (DatabaseNotConfigured, SQLAlchemyError):
        print("SKIP: database not reachable, ownership test not run.")
        return

    row = {"area": "A", "requirement_name": "R", "department": "PFA", "applicability": STATUS_VERIFY,
           "legal_nature": "Unclear", "explanation": "x", "conditions": [], "required_documents": [],
           "sources": [], "verification_status": NEEDS_VERIFICATION, "needs_review": True, "review_reason": ""}
    data = {"status": "completed", "model_name": "t", "profile_snapshot": {}, "missing_info": [], "notes": []}
    try:
        with get_session() as s:
            crud.create_assessment(s, a_id, biz_id, data, [row])
        try:
            with get_session() as s:
                crud.create_assessment(s, b_id, biz_id, data, [row])
            check(False, "another user cannot save an assessment for my business")
        except PermissionError:
            check(True, "another user cannot save an assessment for my business")
        with get_session() as s:
            check(crud.get_latest_assessment(s, b_id, biz_id) is None, "another user cannot read my assessment")
            found = crud.get_latest_assessment(s, a_id, biz_id)
            check(found is not None and len(found[1]) == 1, "the owner can read their assessment")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades


# ---------------------------------------------------------------- live
def run_live() -> None:
    profiles = {
        "Cafe (planning, dine-in)": CAFE | {"operating_status": "planning", "staff_count": 3},
        "Bakery (operating, packaged food)": BAKERY | {"staff_count": 12, "details": {
            "service_modes": ["takeaway", "delivery"], "sells_packaged_food": True, "existing_licences": ""}},
        "Caterer (private limited)": CAFE | {"business_type": "catering", "business_structure": "private_limited",
                                             "staff_count": 25, "details": {
            "service_modes": ["wholesale", "delivery"], "sells_packaged_food": False, "existing_licences": ""}},
    }
    results = {}
    for name, profile in profiles.items():
        print(f"\n=== {name}")
        res = agent.discover_requirements(profile, progress=lambda i, t, n: print(f"  [{min(i + 1, t)}/{t}] {n}") if i < t else None)
        results[name] = res
        check(res.status in ("completed", "partial"), f"{name}: assessment ran ({res.status}) {res.message}")
        for r in res.requirements:
            if r.applicability != STATUS_VERIFY:
                check(any(s["cited"] for s in r.sources), f"{name}: '{r.requirement_name}' has a cited source")
        print("  counts:", res.counts())
    names = sorted({r.requirement_name for res in results.values() for r in res.requirements})
    print("\n=== Comparison (status per profile)")
    for n in names:
        row = [next((r.applicability for r in res.requirements if r.requirement_name == n), "-") for res in results.values()]
        print(f"  {n[:55]:55} | " + " | ".join(f"{x[:12]:12}" for x in row))
    print("\nPlease read a few results against the PDFs: the page number and passage must support the claim.")


if __name__ == "__main__":
    if "--live" in sys.argv:
        run_live()
    else:
        test_guardrails()
        test_profile_text()
        test_agent()
        test_ownership()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")