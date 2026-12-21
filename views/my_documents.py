"""My Documents: optional upload, automatic review and review details."""
from __future__ import annotations

import logging
import uuid
from datetime import date
from html import escape

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from core.assessment_service import load_latest_assessment
from core.auth import current_user_id
from core.business_service import load_business
from core.database import DatabaseNotConfigured
from core.document_service import (
    MAX_DOCUMENTS_PER_BUSINESS, delete_document, list_documents_view, review_stored_document, upload_document,
)
from core.navigation import set_current_page
from documents.checklist import overview
from documents.dates import expiry_state, fmt
from documents.extract import ocr_available
from documents.files import UploadError
from documents.types import type_label
from ui.components import (
    demo_banner, empty_state, form_section, loading_state, metric_card, page_header, primary_button,
    render_html, secondary_button, section_title, simple_table, status_badge,
)

logger = logging.getLogger(__name__)

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
FLASH_KEY, CONFIRM_KEY = "docs_flash", "docs_confirm_delete"

STATUS = {
    "not_reviewed": ("Not reviewed", "neutral"),
    "reviewed": ("No issues flagged", "success"),
    "needs_review": ("Needs manual review", "warning"),
    "possibly_expired": ("Possibly expired", "danger"),
    "unreadable": ("Could not read", "danger"),
    "failed": ("Review failed", "danger"),
}
CHECK_LABELS = {"ok": ("Looks consistent", "success"), "review": ("Please check", "warning"), "info": ("Note", "neutral")}
FIELD_ROWS = (("business_name", "Business name"), ("registration_number", "Registration number"),
              ("issuing_authority", "Issuing authority"), ("issue_date", "Issue date"), ("expiry_date", "Expiry date"))


def _badge(status: str):
    label, tone = STATUS.get(status, STATUS["not_reviewed"])
    return status_badge(label, tone)


def _ul(items: list) -> str:
    return '<ul class="rf-ul">' + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>"


def _detail(label: str, body_html: str) -> None:
    render_html(f'<div class="rf-detail-label">{escape(label)}</div><div class="rf-detail-text">{body_html}</div>')


def _expiry_text(d: dict) -> str:
    expiry = d["expiry_date"]
    if not expiry:
        return "Not found"
    state = expiry_state(expiry, date.today())
    return fmt(expiry) + (" (past)" if state == "expired" else " (soon)" if state == "soon" else "")


# ------------------------------------------------------------ upload
def _render_upload(owner_id, business: dict) -> None:
    with form_section(
        "Upload a document",
        f"PDF, JPG, JPEG or PNG, up to 5 MB (maximum {MAX_DOCUMENTS_PER_BUSINESS} documents). Your files are "
        "private to your account and are never added to the public regulatory knowledge base.",
    ):
        with st.form("doc_upload_form", clear_on_submit=True, border=False):
            file = st.file_uploader("Choose a file", type=["pdf", "jpg", "jpeg", "png"],
                                    accept_multiple_files=False, key="doc_file")
            use_ai = st.checkbox(
                "Use AI to read the document", value=True, key="doc_use_ai",
                help="When ticked, up to 8,000 characters of the document's text (not the image) are sent to "
                     "our AI provider, Groq. When unticked, only basic automatic rules are used.",
            )
            submitted = st.form_submit_button("Upload and review", type="primary")
        st.caption("Please do not upload personal identity documents such as a CNIC or passport. "
                   "We do not store the text read from your document, only the fields found and short quotes.")

    if not submitted:
        return
    if file is None:
        st.error("Please choose a file first.")
        return
    try:
        with loading_state("Reading and reviewing your document. Scanned files can take up to a minute..."):
            result = upload_document(owner_id, business["id"], file.name, file.getvalue(), use_ai)
    except UploadError as err:
        st.error(str(err))
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
    except (SQLAlchemyError, PermissionError):
        logger.exception("Document upload failed")
        st.error(DB_UNAVAILABLE)
    except Exception:
        logger.exception("Document upload failed")
        st.error("Something went wrong while reading this file. Please try again.")
    else:
        label = STATUS.get(result["status"], STATUS["not_reviewed"])[0]
        st.session_state[FLASH_KEY] = f'"{result["filename"]}" was uploaded. Review result: {label}.'
        st.rerun()


# ------------------------------------------------------------ details
def _render_details(d: dict) -> None:
    review = d["review"] or {}
    fields = d["fields"] or {}
    render_html(f"{_badge(d['review_status'])} {status_badge(type_label(d['document_type']), 'info')}")
    if d["review_summary"]:
        _detail("Summary", escape(d["review_summary"]))

    for flag in review.get("flags", []):
        (st.info if flag["level"] == "info" else st.warning)(flag["message"])

    rows = []
    for key, label in FIELD_ROWS:
        f = fields.get(key)
        if not f:
            rows.append((label, "Not found", "", ""))
            continue
        value = f["value"]
        if key.endswith("_date"):
            try:
                value = fmt(date.fromisoformat(value)) + (" (could also be month first)" if f.get("ambiguous") else "")
            except ValueError:
                pass
        rows.append((label, value, "AI" if f.get("source") == "ai" else "Automatic rules", f.get("evidence") or ""))
    for item in fields.get("other_details", []):
        rows.append((item["label"], item["value"], "AI", ""))
    _detail("What was found in the document", "")
    simple_table(["Field", "Found in the document", "Read by", "Text it came from"], rows)

    if review.get("missing"):
        _detail("Missing information", _ul(review["missing"]))
    if review.get("checks"):
        _detail("Checks", "")
        simple_table(["Check", "Result", "Detail"],
                     [(c["name"], status_badge(*CHECK_LABELS.get(c["result"], CHECK_LABELS["info"])), c["detail"])
                      for c in review["checks"]])

    if review.get("checklist_links"):
        _detail("May relate to these checklist items",
                _ul([f'{l["requirement"]} ({l["applicability"]}, {l["department"]})' for l in review["checklist_links"]]))
    if review.get("required_documents_named"):
        _detail("Documents named in the sources for these items", _ul(review["required_documents_named"]))
    for note in review.get("notes", []):
        st.caption(note)

    info = review.get("extraction") or {}
    if info:
        conf = f', OCR confidence about {info["confidence"]:.0f}%' if info.get("confidence") is not None else ""
        st.caption(f'Text read by: {info.get("method", "n/a")}{conf}  ·  Pages: {info.get("pages", "n/a")}  ·  '
                   f'AI used: {"yes" if d["used_ai"] else "no"}')
    st.caption("This is an automatic check only. It cannot confirm that a document is genuine, issued or approved "
               "by any authority, or legally valid. Please compare it with the original.")


def _render_actions(owner_id, d: dict) -> None:
    doc_id = d["id"]
    c1, c2, c3, _ = st.columns([1.2, 1.4, 1, 2])
    with c1:
        use_ai = st.checkbox("Use AI", value=True, key=f"doc_ai_{doc_id}")
    with c2:
        again = secondary_button("Review again", key=f"doc_again_{doc_id}", icon_name=":material/refresh:")
    with c3:
        delete = secondary_button("Delete", key=f"doc_del_{doc_id}", icon_name=":material/delete:")

    if again:
        try:
            with loading_state("Reviewing again..."):
                review_stored_document(owner_id, uuid.UUID(doc_id), use_ai)
        except (SQLAlchemyError, LookupError):
            logger.exception("Re-review failed")
            st.error(DB_UNAVAILABLE)
        else:
            st.session_state[FLASH_KEY] = "The document was reviewed again."
            st.rerun()

    if delete:
        st.session_state[CONFIRM_KEY] = doc_id
    if st.session_state.get(CONFIRM_KEY) == doc_id:
        st.warning("Delete this document permanently? This cannot be undone.")
        y, n, _ = st.columns([1, 1, 3])
        with y:
            confirmed = primary_button("Yes, delete", key=f"doc_yes_{doc_id}")
        with n:
            cancelled = secondary_button("Cancel", key=f"doc_no_{doc_id}")
        if confirmed:
            try:
                delete_document(owner_id, uuid.UUID(doc_id))
            except SQLAlchemyError:
                logger.exception("Delete failed")
                st.error(DB_UNAVAILABLE)
                return
            st.session_state.pop(CONFIRM_KEY, None)
            st.session_state[FLASH_KEY] = "The document was deleted."
            st.rerun()
        if cancelled:
            st.session_state.pop(CONFIRM_KEY, None)
            st.rerun()


# ------------------------------------------------------------ list and checklist
def _render_list(owner_id, docs: list) -> None:
    if not docs:
        empty_state("No documents yet",
                    "Uploading is optional. Documents you upload will appear here with an automatic review. "
                    "The review is a helpful check only. It does not confirm a document is genuine or legally valid.",
                    "file-text")
        return

    attention = sum(1 for d in docs if d["review_status"] in ("needs_review", "unreadable", "failed"))
    expired = sum(1 for d in docs if d["review_status"] == "possibly_expired")
    c1, c2, c3 = st.columns(3)
    with c1:
        metric_card("Documents", str(len(docs)), None, "file-text", "teal")
    with c2:
        metric_card("Need manual review", str(attention), None, "alert-triangle", "amber")
    with c3:
        metric_card("Possibly expired", str(expired), None, "clock", "neutral")

    section_title("Your documents")
    simple_table(
        ["Document", "Type", "Uploaded", "Expiry date", "Review status"],
        [(d["filename"], type_label(d["document_type"]), f'{d["uploaded_at"]:%d %b %Y}',
          _expiry_text(d), _badge(d["review_status"])) for d in docs],
    )
    st.write("")
    for d in docs:
        label = f'View review details · {d["filename"]} · {STATUS.get(d["review_status"], STATUS["not_reviewed"])[0]}'
        with st.expander(label):
            _render_details(d)
            _render_actions(owner_id, d)


def _render_checklist(owner_id, business: dict, docs: list) -> None:
    section_title("Your checklist and documents",
                  "How your documents relate to the requirements in your latest Compliance Assessment. Uploading is optional.")
    try:
        assessment = load_latest_assessment(owner_id, business["id"])
    except Exception:
        logger.warning("Could not load the assessment for the overview")
        assessment = None
    if assessment is None:
        st.info("Run the Compliance Assessment to see how your documents relate to your checklist.")
        secondary_button("Go to Compliance Assessment", key="docs_go_assessment",
                         on_click=set_current_page, args=("compliance_assessment",))
        return
    rows = overview(assessment["requirements"], docs)
    if not rows:
        st.info("None of the requirements in your latest assessment relate to the document types we can review.")
        return
    simple_table(
        ["Checklist topic", "Requirements", "Document types that may relate", "Uploaded"],
        [(r["area"], "; ".join(f'{q["requirement_name"]} ({q["applicability"]})' for q in r["requirements"]),
          ", ".join(r["document_types"]),
          ", ".join(d["filename"] for d in r["documents"]) or "None uploaded (optional)") for r in rows],
    )
    st.caption("A document listed here does not mean a requirement is met. Only the relevant authority can confirm that.")


# ------------------------------------------------------------ page
def render() -> None:
    page_header("My Documents", "Upload business documents for an optional, AI-assisted review.",
                eyebrow="Documents", badge=status_badge("Optional", "info"))
    flash = st.session_state.pop(FLASH_KEY, None)
    if flash:
        st.success(flash)

    owner_id = current_user_id()
    try:
        business = load_business(owner_id)
        docs = list_documents_view(owner_id, business["id"]) if business else []
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading documents failed")
        st.error(DB_UNAVAILABLE)
        return

    if business is None:
        empty_state("Complete your business profile first",
                    "Documents are linked to your business, so please save your business profile before uploading.",
                    "store")
        secondary_button("Go to Business Profile", key="docs_go_profile",
                         on_click=set_current_page, args=("business_profile",))
        return

    demo_banner("Uploading is optional. The review is an automatic check only. It does not confirm that a "
                "document is genuine, issued or approved by any authority, or legally valid.")
    if not ocr_available():
        st.warning("OCR is not available, so scanned PDFs and photos cannot be read. Text-based PDFs still work. "
                   "To enable OCR, install Tesseract and set TESSERACT_CMD in your .env file, then restart the app.")

    _render_upload(owner_id, business)
    _render_list(owner_id, docs)
    _render_checklist(owner_id, business, docs)