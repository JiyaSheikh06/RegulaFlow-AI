"""Automated checks for the RAG pipeline.

Run:  python -m scripts.test_rag
Parts 1-2 need no documents. Parts 3-6 need a built knowledge base (python -m rag.ingest).
Optional: create data/regulatory_docs/eval_questions.json (format shown in the instructions).
"""
import json
import sys
import tempfile
from pathlib import Path

from rag.answer import ask
from rag.config import EVAL_PATH
from rag.pdf_text import clean_pages, clean_text
from rag.retrieve import retrieve
from rag.sources import ManifestError, load_sources
from rag.store import get_collection

FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


def _entry(**changes) -> dict:
    base = {
        "file": "doc.pdf", "title": "Test title", "department": "Test dept",
        "source_url": "https://example.org/page", "jurisdiction": "Punjab",
        "publication_date": "Not provided", "effective_date": "Not provided",
        "verification_date": "2020-01-01", "version": "Not provided", "verified": True,
    }
    return base | changes


def _load(entries: list[dict]):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "doc.pdf").write_bytes(b"")  # empty stand-in file, only checks the register rules
        manifest = folder / "sources.json"
        manifest.write_text(json.dumps({"sources": entries}), encoding="utf-8")
        return load_sources(manifest, folder)


def test_source_register() -> None:
    check(len(_load([_entry()])) == 1, "a complete, verified entry is accepted")
    bad_cases = {
        "not verified": _entry(verified=False),
        "placeholder URL": _entry(source_url="REPLACE_WITH_URL"),
        "invalid URL": _entry(source_url="not a url"),
        "unsupported jurisdiction": _entry(jurisdiction="Karachi"),
        "bad date format": _entry(publication_date="12/03/2024"),
        "future verification date": _entry(verification_date="2999-01-01"),
        "missing title": _entry(title=""),
        "path traversal": _entry(file="../doc.pdf"),
        "missing file": _entry(file="missing.pdf"),
    }
    for label, entry in bad_cases.items():
        try:
            _load([entry])
            check(False, f"register rejects: {label}")
        except ManifestError:
            check(True, f"register rejects: {label}")


def test_cleaning() -> None:
    check(clean_text("pre-\nmises are clean") == "premises are clean", "hyphenated line breaks are re-joined")
    check(clean_text("the food\nbusiness") == "the food business", "mid-sentence line breaks are joined")
    check("3" not in clean_text("First sentence.\n3\nSecond sentence."), "lone page numbers are removed")
    pages = [(i, f"RF HEADER\nBody text number {i} is here.") for i in range(1, 6)]
    check(all("RF HEADER" not in t for _, t in clean_pages(pages)), "repeated headers are removed")


def test_knowledge_base() -> None:
    collection = get_collection()
    if collection is None or collection.count() == 0:
        print("SKIP: knowledge base is empty. Run `python -m rag.ingest` for the remaining checks.")
        return

    data = collection.get(include=["metadatas"])
    required = ["title", "department", "source_url", "jurisdiction", "publication_date",
                "effective_date", "verification_date", "version", "page"]
    complete = all(all(str(m.get(k, "")).strip() for k in required) for m in data["metadatas"])
    check(complete, f"all {len(data['metadatas'])} chunks have complete source metadata")
    check(not any("REPLACE_" in str(m.get("source_url")) for m in data["metadatas"]), "no placeholder URLs stored")

    for question in ["Who won the cricket world cup final?", "Which smartphone should I buy this year?"]:
        result = retrieve(question)
        closest = f"{result.closest_distance:.3f}" if result.closest_distance is not None else "n/a"
        check(result.status == "no_source", f"off-topic question finds no source (closest distance {closest}): {question}")
        answer = ask(question)
        check(answer.status == "no_source" and not answer.sources and "Needs Verification" in answer.text,
              "off-topic answer says Needs Verification and lists no sources")

    jurisdiction = data["metadatas"][0]["jurisdiction"]
    filtered = retrieve("food business requirements", jurisdictions=[jurisdiction], max_distance=2.0)
    check(bool(filtered.chunks) and all(c.metadata["jurisdiction"] == jurisdiction for c in filtered.chunks),
          f"jurisdiction filter only returns '{jurisdiction}' passages")


def test_golden_questions() -> None:
    if not EVAL_PATH.exists():
        print("SKIP: no eval_questions.json (optional, see instructions).")
        return
    questions = json.loads(EVAL_PATH.read_text(encoding="utf-8")).get("questions", [])
    for item in questions:
        result = retrieve(item["question"])
        titles = {c.metadata["title"] for c in result.chunks}
        check(item["expected_title"] in titles, f"relevant document retrieved for: {item['question']}")


if __name__ == "__main__":
    test_source_register()
    test_cleaning()
    test_knowledge_base()
    test_golden_questions()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")