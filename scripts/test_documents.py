"""Checks the document upload and review pipeline.

  python -m scripts.test_documents                       offline checks (no Groq key needed)
  python -m scripts.test_documents --make-samples        write FAKE sample files to data/sample_uploads/
  python -m scripts.test_documents --live                real Groq reading of a sample document
Option: --business "My Cafe"   (the name used in the sample files)
"""
import argparse
import io
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

import documents.analyze as analyze
from agents.areas import AREAS
from documents.analyze import AIUnavailable, analyze_document
from documents.checklist import AREA_NAME, links_for
from documents.dates import find_dates, rule_dates
from documents.extract import ExtractedText, extract, ocr_available
from documents.files import MAX_FILE_BYTES, MAX_PDF_PAGES, UploadError, safe_filename, validate_upload
from documents.review import name_similarity, review_document
from documents.types import DOC_TYPES, keyword_type

FAILURES: list[str] = []
SAMPLE_DIR = Path("data/sample_uploads")


def check(condition: bool, message: str) -> None:
    print(("PASS: " if condition else "FAIL: ") + message)
    if not condition:
        FAILURES.append(message)


def raises(fn, exc=UploadError) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


# ---------------------------------------------------------------- sample builders
def make_pdf(lines: list, pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        y = 80
        for line in lines:
            page.insert_text((60, y), line, fontsize=12)
            y += 22
    data = doc.tobytes()
    doc.close()
    return data


def make_png(lines: list, size=(1400, 700)) -> bytes:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=40)
    except TypeError:
        font = ImageFont.load_default()
    y = 40
    for line in lines:
        draw.text((50, y), line, fill="black", font=font)
        y += 70
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def scanned_pdf(lines: list) -> bytes:
    """A PDF whose only content is a picture of text (no text layer)."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=make_png(lines))
    data = doc.tobytes()
    doc.close()
    return data


def sample_lines(business: str, issue, expiry, numbers=True) -> list:
    lines = ["SAMPLE FOOD BUSINESS LICENCE", "FOR SOFTWARE TESTING ONLY - NOT A REAL DOCUMENT", "",
             f"Issued to: {business}", "Issuing authority: Sample Authority"]
    if numbers:
        lines += ["Licence No: SAMPLE-12345", f"Date of Issue: {issue:%d %B %Y}", f"Valid until: {expiry:%d %B %Y}"]
    return lines


def licence_text(issue, expiry, name="Test Cafe", reg="TC-12345") -> str:
    lines = ["FOOD BUSINESS LICENCE", f"Issued to: {name}"]
    if reg:
        lines.append(f"Licence No: {reg}")
    if issue:
        lines.append(f"Date of Issue: {issue:%d %B %Y}")
    if expiry:
        lines.append(f"Valid until: {expiry:%d %B %Y}")
    return "\n".join(lines)


def fake_ai(issue=None, expiry=None, name="Test Cafe", reg="TC-12345", doc_type="food_licence") -> dict:
    def f(value, evidence=""):
        return {"value": value, "evidence": evidence}
    return {
        "document_type": doc_type, "type_evidence": "FOOD BUSINESS LICENCE",
        "business_name": f(name, f"Issued to: {name}"), "registration_number": f(reg or "", f"Licence No: {reg}"),
        "issuing_authority": f(""), "issue_date": f(f"{issue:%d %B %Y}" if issue else ""),
        "expiry_date": f(f"{expiry:%d %B %Y}" if expiry else ""), "other_details": [],
    }


def use_ai(value) -> None:
    def _ask(text):
        if isinstance(value, Exception):
            raise value
        return value
    analyze._ask_ai = _ask


def run_review(text, ai=None, conf=None, business="Test Cafe", requirements=None):
    if ai is not None:
        use_ai(ai)
    analysis = analyze_document(text, use_ai=ai is not None) if text.strip() else None
    ext = ExtractedText(text=text, method="ocr" if conf is not None else ("text" if text else "none"),
                        pages=1, ocr_pages=1 if conf is not None else 0, confidence=conf)
    return review_document(analysis, ext, business, requirements, date.today())


# ---------------------------------------------------------------- 1. file validation
def test_files() -> None:
    pdf, png = make_pdf(["hello"]), make_png(["hello"])
    check(raises(lambda: validate_upload("a.txt", b"hello")), "a .txt file is rejected")
    check(raises(lambda: validate_upload("a.pdf", b"")), "an empty file is rejected")
    check(raises(lambda: validate_upload("a.pdf", b"just text")), "a text file renamed to .pdf is rejected")
    check(raises(lambda: validate_upload("a.jpg", png)), "a PNG renamed to .jpg is rejected")
    check(raises(lambda: validate_upload("a.pdf", b"%PDF-" + b"0" * MAX_FILE_BYTES)), "a file over 5 MB is rejected")
    check(raises(lambda: validate_upload("a.pdf", b"%PDF-1.4 broken")), "a damaged PDF is rejected")

    locked_doc = pymupdf.open()
    locked_doc.new_page()
    locked = locked_doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner-secret", user_pw="user-secret")
    check(raises(lambda: validate_upload("locked.pdf", locked)), "a password-protected PDF is rejected")
    check(raises(lambda: validate_upload("long.pdf", make_pdf([], pages=MAX_PDF_PAGES + 1))), "a PDF over the page limit is rejected")

    buf = io.BytesIO()
    Image.new("L", (7000, 7000), 255).save(buf, "PNG")
    check(raises(lambda: validate_upload("huge.png", buf.getvalue())), "an image with too many pixels is rejected")

    ok = validate_upload("Licence (1).PDF", pdf)
    check(ok.kind == "pdf" and ok.pages == 1 and len(ok.sha256) == 64, "a valid PDF is accepted")
    check(validate_upload("scan.png", png).kind == "png", "a valid PNG is accepted")
    jpg = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(jpg, "JPEG")
    check(validate_upload("scan.jpeg", jpg.getvalue()).kind == "jpg", "a valid JPEG is accepted")
    check(safe_filename("../../etc/passwd.pdf", "pdf") == "passwd.pdf", "path parts are removed from file names")
    check("<" not in safe_filename("a<script>.pdf", "pdf"), "special characters are removed from file names")


# ---------------------------------------------------------------- 2. dates, types, names
def test_dates_types_names() -> None:
    def first(text):
        hits = find_dates(text)
        return hits[0] if hits else None

    h = first("12/03/2025")
    check(h and h.value == date(2025, 3, 12) and h.ambiguous, "12/03/2025 is read day-first and flagged ambiguous")
    h = first("25/03/2025")
    check(h and h.value == date(2025, 3, 25) and not h.ambiguous, "25/03/2025 is read day-first, not ambiguous")
    h = first("03/25/2025")
    check(h and h.value == date(2025, 3, 25) and not h.ambiguous, "03/25/2025 can only be month-first")
    check(first("2025-03-25").value == date(2025, 3, 25), "ISO dates are read")
    check(first("5 March 2025").value == date(2025, 3, 5), "'5 March 2025' is read")
    check(first("March 5, 2025").value == date(2025, 3, 5), "'March 5, 2025' is read")
    check(first("31/04/2025") is None, "an impossible date is not read")
    found = rule_dates("Valid from 01 January 2024 to 31 December 2025")
    check(found["issue_date"].value == date(2024, 1, 1) and found["expiry_date"].value == date(2025, 12, 31),
          "'valid from ... to ...' gives an issue and an expiry date")
    check(keyword_type("This is a Food Business Licence") == "food_licence", "keyword type: food licence")
    check(keyword_type("Random invoice for chairs") is None, "keyword type: unknown text gives no type")
    check(keyword_type("National Identity Card of the holder") == "personal_id", "keyword type: personal ID")
    check(name_similarity("Test Cafe Pvt Ltd", "Test Cafe") >= 0.85, "legal suffixes do not break a name match")
    check(name_similarity("Test Cafe", "Another Bakery") < 0.6, "different names do not match")
    area_keys = {a.key for a in AREAS}
    check(all(k in area_keys for t in DOC_TYPES.values() for k in t.area_keys), "all document types link to real checklist areas")


# ---------------------------------------------------------------- 3. grounded analysis
def test_analysis() -> None:
    today = date.today()
    issue, expiry = today - timedelta(days=100), today + timedelta(days=400)
    text = licence_text(issue, expiry) + "\nCategory: Restaurant"

    ai = fake_ai(issue, expiry)
    ai["other_details"] = [{"label": "Category", "value": "Restaurant", "evidence": ""},
                           {"label": "Invented", "value": "Not in the text at all", "evidence": ""}]
    use_ai(ai)
    a = analyze_document(text, True)
    check(a.doc_type == "food_licence" and a.type_source == "ai" and a.used_ai, "AI type is accepted when the text supports it")
    check(a.fields["business_name"]["value"] == "Test Cafe" and a.fields["business_name"]["evidence"], "a grounded name is kept with its evidence")
    check(a.fields["registration_number"]["source"] == "ai", "a grounded registration number is kept")
    check(a.fields["issue_date"]["value"] == issue.isoformat() and a.fields["expiry_date"]["value"] == expiry.isoformat(), "grounded dates are kept")
    check([d["label"] for d in a.details] == ["Category"], "an invented detail is dropped, a grounded one is kept")

    use_ai(fake_ai(issue, expiry, reg="ZZ-99999"))
    a = analyze_document(text, True)
    check(a.fields["registration_number"]["source"] == "rules" and a.fields["registration_number"]["value"] == "TC-12345",
          "an invented registration number is dropped and the rule-based one is used")
    check(any("registration number" in m for _, m in a.flags), "the dropped registration number is flagged")

    bad = fake_ai(issue, expiry)
    bad["expiry_date"] = {"value": "01 January 2031", "evidence": ""}
    use_ai(bad)
    a = analyze_document(text, True)
    check(a.fields["expiry_date"]["value"] == expiry.isoformat() and a.fields["expiry_date"]["source"] == "rules",
          "an invented expiry date is dropped, the printed one is used")
    check(any("expiry date" in m for _, m in a.flags), "the invented expiry date is flagged")

    use_ai(fake_ai(issue, expiry, doc_type="tax_registration"))
    check(any("disagree" in m for _, m in analyze_document(text, True).flags), "an AI/keyword type disagreement is flagged")

    use_ai(RuntimeError("boom"))
    a = analyze_document(text, True)
    check(not a.used_ai and a.doc_type == "food_licence" and any("failed" in m for _, m in a.flags),
          "when the AI fails, rules still work and the failure is flagged")
    use_ai(AIUnavailable())
    check(any("not set up" in m for _, m in analyze_document(text, True).flags), "a missing Groq key is reported")

    a = analyze_document(text, False)
    check(not a.used_ai and a.doc_type == "food_licence" and "business_name" not in a.fields
          and a.fields["expiry_date"]["value"] == expiry.isoformat(), "without AI: type and dates from rules, no name")
    check(analyze_document("Some unrelated text about chairs", False).doc_type == "other", "unknown text gives type 'other'")


# ---------------------------------------------------------------- 4. review results
def test_review() -> None:
    today = date.today()

    def lic(issue_days, expiry_days, **kw):
        issue = today + timedelta(days=issue_days) if issue_days is not None else None
        expiry = today + timedelta(days=expiry_days) if expiry_days is not None else None
        return run_review(licence_text(issue, expiry), ai=fake_ai(issue, expiry), **kw)

    r = lic(-100, 400)
    check(r["review_status"] == "reviewed" and r["expiry_date"] == today + timedelta(days=400), "a complete, current licence has no flags")
    check("valid" not in r["review_status"] and "approved" not in r["review_summary"].lower(), "the result never claims approval")
    check(lic(-800, -30)["review_status"] == "possibly_expired", "a past expiry date gives 'possibly expired'")
    soon = lic(-300, 10)
    check(soon["review_status"] == "reviewed" and any("within" in c["detail"] for c in soon["review"]["checks"]),
          "an expiry within 30 days is noted, not flagged")
    check(lic(-100, None)["review_status"] == "needs_review" and "Expiry date was not found" in lic(-100, None)["review"]["missing"],
          "a missing expiry date is listed as missing information")
    check(lic(5, 400)["review_status"] == "needs_review", "a future issue date needs review")
    check(lic(-100, -200)["review_status"] != "reviewed", "an expiry before the issue date is not accepted silently")
    check(lic(-100, 400, business="Another Bakery")["review_status"] == "needs_review", "a name that differs from the profile needs review")
    check(lic(-100, 400, business="Test Cafe Pvt Ltd")["review_status"] == "reviewed", "a legal-form difference in the name is accepted")
    low = lic(-100, 400, conf=40.0)
    check(low["review_status"] == "needs_review" and any("scan quality" in f["message"] for f in low["review"]["flags"]),
          "low OCR confidence is flagged for human review")
    check(lic(-100, 400, conf=92.0)["review_status"] == "reviewed", "good OCR confidence is only noted")

    amb = run_review("FOOD BUSINESS LICENCE\nLicence No: TC-12345\nDate of Issue: 01/02/2025\nValid until: 31/12/2099")
    check(any(c["name"] == "Issue date" and c["result"] == "review" for c in amb["review"]["checks"]), "an ambiguous date is flagged")

    check(run_review("")["review_status"] == "unreadable", "empty text gives 'could not read'")
    check(run_review("National Identity Card of the holder, number 12345")["review_status"] == "needs_review", "a personal ID is flagged")

    reqs = [{"area": AREA_NAME["licensing"], "requirement_name": "Licence rule", "department": "PFA",
             "applicability": "Mandatory", "required_documents": ["Licence copy"]}]
    r = lic(-100, 400, requirements=reqs)
    check(len(r["review"]["checklist_links"]) == 1 and r["review"]["required_documents_named"] == ["Licence copy"],
          "a licence links to the licensing requirement and the document named in the source")
    check(links_for("tax_registration", reqs) == [], "a different document type does not link to it")
    check(any("Compliance Assessment" in n for n in lic(-100, 400)["review"]["notes"]), "without an assessment the page says to run one")


# ---------------------------------------------------------------- 5. text extraction
def test_extraction() -> None:
    lines = licence_text(date.today(), date.today() + timedelta(days=400)).splitlines()
    ext = extract(make_pdf(lines), "pdf")
    check(ext.method == "text" and "Test Cafe" in ext.text, "PyMuPDF reads text from a normal PDF")
    blank = extract(make_pdf([]), "pdf")
    check(blank.method == "none" and not blank.text.strip(), "a blank page gives no text")
    if ocr_available():
        scanned = extract(scanned_pdf(["LICENCE NO 12345", "TEST CAFE"]), "pdf")
        check("12345" in scanned.text.replace(" ", "") and scanned.method == "ocr", "OCR reads a scanned PDF page")
        image = extract(make_png(["LICENCE NO 12345", "TEST CAFE"]), "png")
        check("12345" in image.text.replace(" ", "") and image.confidence is not None, "OCR reads an image and reports confidence")
    else:
        check(bool(extract(make_png(["hello"]), "png").warnings), "without Tesseract an image gives a clear warning")
        print("SKIP: Tesseract not available. Install it and set TESSERACT_CMD to run the OCR checks.")


# ---------------------------------------------------------------- 6. database and ownership
def test_database() -> None:
    from sqlalchemy import delete, func, select
    from sqlalchemy.exc import SQLAlchemyError

    from core import document_service as svc
    from core.database import DatabaseNotConfigured, get_session
    from db import crud
    from db.models import DocumentFile, User

    tag = uuid.uuid4().hex[:8]
    try:
        with get_session() as s:
            a = User(email=f"a-{tag}@docs-test.invalid", full_name="A", password_hash="not-a-real-hash")
            b = User(email=f"b-{tag}@docs-test.invalid", full_name="B", password_hash="not-a-real-hash")
            s.add_all([a, b])
            s.flush()
            a_id, b_id = a.id, b.id
            biz_id = crud.create_business(s, a_id, {"name": "Test Cafe", "business_type": "cafe",
                                                    "city": "Lahore", "address": "Test Road 1"}).id
    except (DatabaseNotConfigured, SQLAlchemyError):
        print("SKIP: database not reachable, ownership checks not run.")
        return

    pdf = make_pdf(licence_text(date.today() - timedelta(days=50), date.today() + timedelta(days=300)).splitlines())
    try:
        result = svc.upload_document(a_id, str(biz_id), "sample licence.pdf", pdf, use_ai=False)
        check(result["status"] in ("reviewed", "needs_review", "possibly_expired"), f"an upload is stored and reviewed ({result['status']})")
        view = svc.list_documents_view(a_id, str(biz_id))
        check(len(view) == 1 and view[0]["document_type"] == "food_licence" and view[0]["expiry_date"] is not None,
              "the review result is saved with the document")
        doc_id = uuid.UUID(view[0]["id"])
        check(raises(lambda: svc.upload_document(a_id, str(biz_id), "again.pdf", pdf, False)), "the same file cannot be uploaded twice")

        check(svc.list_documents_view(b_id, str(biz_id)) == [], "another user cannot list my documents")
        check(raises(lambda: svc.upload_document(b_id, str(biz_id), "b.pdf", pdf, False), PermissionError),
              "another user cannot upload into my business")
        check(raises(lambda: svc.review_stored_document(b_id, doc_id, False), LookupError), "another user cannot review my document")
        check(svc.delete_document(b_id, doc_id) is False, "another user cannot delete my document")
        with get_session() as s:
            check(crud.get_document_with_content(s, b_id, doc_id) is None, "another user cannot read my file")
            check(crud.update_document_review(s, b_id, doc_id, {"review_status": "reviewed"}) is None, "another user cannot change my review")
            check(crud.get_document_with_content(s, a_id, doc_id) is not None, "the owner can read their file")

        check(svc.delete_document(a_id, doc_id) is True, "the owner can delete a document")
        with get_session() as s:
            left = s.scalar(select(func.count()).select_from(DocumentFile).where(DocumentFile.document_id == doc_id))
        check(left == 0 and svc.list_documents_view(a_id, str(biz_id)) == [], "deleting a document also deletes its stored file")
    finally:
        with get_session() as s:
            s.execute(delete(User).where(User.id.in_([a_id, b_id])))  # cascades


# ---------------------------------------------------------------- samples and live
def make_samples(business: str) -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today()
    good = sample_lines(business, today - timedelta(days=200), today + timedelta(days=400))
    files = {
        "sample_licence.pdf": make_pdf(good),
        "sample_expired.pdf": make_pdf(sample_lines(business, today - timedelta(days=800), today - timedelta(days=30))),
        "sample_missing_info.pdf": make_pdf(sample_lines(business, None, None, numbers=False)),
        "sample_licence_scan.png": make_png(good[:5] + good[5:]),
        "sample_scanned.pdf": scanned_pdf(good),
        "sample_invalid.pdf": b"This is plain text pretending to be a PDF.",
    }
    for name, data in files.items():
        (SAMPLE_DIR / name).write_bytes(data)
        print(f"  wrote {SAMPLE_DIR / name}")
    print("\nAll content is FAKE and marked as a software test sample.")


def run_live(business: str) -> None:
    today = date.today()
    text = "\n".join(sample_lines(business, today - timedelta(days=200), today + timedelta(days=400)))
    analysis = analyze_document(text, use_ai=True)
    check(analysis.used_ai, "the real Groq reading ran (otherwise check GROQ_API_KEY and GROQ_MODEL)")
    print("type:", analysis.doc_type, f"({analysis.type_source})")
    for key, value in analysis.fields.items():
        print(f"  {key}: {value['value']}  [{value['source']}]")
    for level, message in analysis.flags:
        print(f"  flag ({level}): {message}")
    norm = analyze._norm(text)
    check(all(analyze._in_text(v["value"], norm) or key.endswith("_date") for key, v in analysis.fields.items()),
          "every extracted value is found in the document text")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--make-samples", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--business", default="Test Cafe")
    args = parser.parse_args()

    if args.make_samples:
        make_samples(args.business)
        sys.exit(0)
    if args.live:
        run_live(args.business)
    else:
        test_files()
        test_dates_types_names()
        test_analysis()
        test_review()
        test_extraction()
        test_database()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")