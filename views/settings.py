"""Settings: account, system readiness, privacy and limitations."""
from __future__ import annotations

import logging

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from core.auth import current_user, current_user_id
from core.config import APP_NAME, APP_VERSION, get_settings
from core.database import DatabaseNotConfigured, check_connection, get_session
from core.health import check_ai_connection, knowledge_base_status, ocr_ready
from db import crud
from ui.components import loading_state, page_header, secondary_button, section_title, simple_table, status_badge

logger = logging.getLogger(__name__)
READY, PROBLEM, OFF = ("Ready", "success"), ("Problem", "danger"), ("Not set up", "neutral")

LIMITATIONS = [
    "This tool gives guidance only. It is not legal advice and it cannot certify compliance, or confirm that a document is genuine, issued by an authority, or legally valid.",
    "AI can make mistakes. Anything uncertain is marked Needs Verification, and every classification should be confirmed with the relevant authority.",
    "Our sources are Punjab-wide and federal. Rules set by city authorities are not covered unless a source for that city has been added.",
    "Some official regulations are scanned images that are not searchable yet, so questions about them show Needs Verification.",
    "Due dates appear only when an official source states one. Your own reminders are not official deadlines.",
    "Document reading uses OCR and AI and can make mistakes, especially on poor scans. Reading is English only.",
]


def render() -> None:
    settings = get_settings()
    user = current_user() or {}
    page_header("Settings", "Your account, system readiness and important limitations.", eyebrow="Account")

    try:
        with get_session() as session:
            business_count = str(crud.count_businesses(session, current_user_id()))
    except (SQLAlchemyError, DatabaseNotConfigured):
        business_count = "Unavailable"

    section_title("Your account")
    simple_table(["Item", "Value"], [("Name", user.get("full_name", "")), ("Email", user.get("email", "")),
                                     ("Businesses saved", business_count)])
    section_title("Application")
    simple_table(["Item", "Value"], [("Application", APP_NAME), ("Version", APP_VERSION), ("Environment", settings.app_env)])

    db_state = check_connection()
    kb = knowledge_base_status()
    if kb["ready"]:
        kb_note = f'{kb["documents"]} documents, {kb["chunks"]} searchable passages ({", ".join(kb["departments"])}).'
        kb_badge = READY
    elif kb["error"]:
        kb_note, kb_badge = "The index could not be opened. Check the app logs.", PROBLEM
    else:
        kb_note, kb_badge = "Empty. Build it with: python -m rag.ingest", OFF

    section_title("System readiness", "Status only. Secret values are never displayed.")
    simple_table(["Component", "Status", "Note"], [
        ("Database (Supabase PostgreSQL)",
         status_badge(*{"connected": READY, "not_configured": OFF, "error": PROBLEM}[db_state]),
         {"connected": "Reachable.", "not_configured": "Add DATABASE_URL.", "error": "Cannot connect. Check DATABASE_URL."}[db_state]),
        ("AI provider (Groq)", status_badge(*(READY if settings.groq_configured else OFF)),
         "A key is set. Use the test below to confirm it works." if settings.groq_configured else "Add GROQ_API_KEY to enable AI features."),
        ("Regulatory knowledge base", status_badge(*kb_badge), kb_note),
        ("OCR (Tesseract)", status_badge(*(READY if ocr_ready() else OFF)),
         "Scanned PDFs and photos can be read." if ocr_ready() else "Not found. Text-based PDFs still work."),
    ])
    c1, c2, _ = st.columns([1.3, 1.3, 3])
    with c1:
        if secondary_button("Test AI connection", key="set_test_ai", icon_name=":material/bolt:"):
            with loading_state("Contacting the AI service..."):
                worked, message = check_ai_connection()
            (st.success if worked else st.error)(message)
    with c2:
        if secondary_button("Refresh status", key="set_refresh", icon_name=":material/refresh:"):
            knowledge_base_status.clear()
            st.rerun()

    section_title("Privacy and your documents")
    st.markdown(
        "- Your documents are stored privately in the database, linked to your account and business. They are never added to the public regulatory knowledge base.\n"
        "- We store the fields found in a document and short quotes, not its full text.\n"
        "- If you tick \"Use AI\" when uploading, up to 8,000 characters of the document's text (never the image) are sent to our AI provider, Groq.\n"
        "- Please do not upload personal identity documents such as a CNIC or passport."
    )
    with st.expander("What this tool cannot do"):
        for item in LIMITATIONS:
            st.markdown(f"- {item}")