"""AI Assistant: chat about the user's compliance, grounded in their records and the official sources."""
from __future__ import annotations

import logging

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from assistant.models import load_context
from assistant.records import suggested_questions
from core.auth import current_user_id
from core.config import get_settings
from core.database import DatabaseNotConfigured
from core.navigation import set_current_page
from ui.components import empty_state, page_header, render_html, secondary_button, status_badge

logger = logging.getLogger(__name__)

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
HISTORY_KEY, PENDING_KEY, FOCUS_KEY = "asst_history", "asst_pending", "asst_focus"
MAX_QUESTIONS, MAX_STORED = 40, 60
DISCLAIMER = ("Guidance only, based on the sources listed. This is not legal advice and does not certify compliance.")
STATUS_BADGE = {
    "answered": ("Based on official sources", "success"), "from_records": ("From your records", "info"),
    "needs_verification": ("Needs Verification", "warning"), "no_source": ("Needs Verification", "warning"),
    "needs_info": ("More details needed", "info"), "declined": ("I can't confirm that", "neutral"),
    "kb_empty": ("Knowledge base empty", "neutral"), "llm_unavailable": ("AI unavailable", "neutral"),
    "llm_error": ("AI unavailable", "neutral"),
}


def _esc(text: str) -> str:
    return text.replace("$", "\\$")


def _queue(question: str) -> None:
    st.session_state[PENDING_KEY] = question


def _clear() -> None:
    for key in (HISTORY_KEY, FOCUS_KEY, PENDING_KEY):
        st.session_state.pop(key, None)


def _kb_ready() -> bool:
    try:
        from rag.store import get_collection

        collection = get_collection()
        return collection is not None and collection.count() > 0
    except Exception:
        return False


def _render_source(s: dict) -> None:
    st.markdown(_esc(f'**{s["label"]}: {s["title"]}** ({s["department"]}, {s["jurisdiction"]}), page {s["page"]}'))
    st.caption(f'Published: {s["publication_date"]} | Effective: {s["effective_date"]} | '
               f'Verified on: {s["verification_date"]} | Version: {s["version"]}')
    st.caption(_esc(s["snippet"]))
    st.markdown(f'[Open official source]({s["source_url"].replace(")", "%29")})')


def _render_sources(sources: list) -> None:
    if not sources:
        return
    cited = [s for s in sources if s.get("cited")]
    other = [s for s in sources if not s.get("cited")]
    with st.expander(f"Sources ({len(sources)})"):
        if cited:
            st.markdown("**Supporting sources**")
            for s in cited:
                _render_source(s)
        if other:
            st.markdown("**Also retrieved (not relied on)**")
            for s in other:
                _render_source(s)


def _render_message(msg: dict, index: int, is_last: bool) -> None:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(_esc(msg["content"]))
            return
        label, tone = STATUS_BADGE.get(msg.get("status"), (None, None))
        if label:
            render_html(str(status_badge(label, tone)))
        st.markdown(_esc(msg["content"]))
        for note in msg.get("notes", []):
            st.warning(note)
        _render_sources(msg.get("sources", []))
        if msg.get("status") in ("answered", "needs_verification", "from_records", "no_source"):
            st.caption(DISCLAIMER)
        if is_last:
            for j, (label_, page) in enumerate(msg.get("actions", [])):
                secondary_button(label_, key=f"asst_act_{index}_{j}", on_click=set_current_page, args=(page,))
            for j, question in enumerate(msg.get("follow_ups", [])[:3]):
                secondary_button(question, key=f"asst_fu_{index}_{j}", on_click=_queue, args=(question,))


def _render_status(ctx) -> None:
    badges = [
        status_badge("Business profile saved" if ctx.business else "No business profile", "success" if ctx.business else "neutral"),
        status_badge(f"Assessment: {len(ctx.requirements)} items" if ctx.assessment else "No assessment yet", "success" if ctx.assessment else "neutral"),
        status_badge(f"Action plan: {len(ctx.tasks)} tasks" if ctx.tasks else "No action plan yet", "success" if ctx.tasks else "neutral"),
        status_badge(f"Documents: {len(ctx.documents)}", "info" if ctx.documents else "neutral"),
    ]
    render_html(" ".join(str(b) for b in badges))
    st.caption("I answer from official sources and from your own records above. I cannot confirm that your business is "
               "compliant, and I will say Needs Verification when I am not sure.")


def _handle(question: str, ctx, history: list) -> None:
    from assistant.engine import answer  # heavy imports, loaded on demand

    with st.chat_message("user"):
        st.markdown(_esc(question))
    try:
        with st.spinner("Checking your records and the official sources..."):
            reply = answer(question, ctx, history=history, focus=st.session_state.get(FOCUS_KEY, ""))
    except Exception:
        logger.exception("Assistant failed")
        st.error("Something went wrong while answering. Please try again.")
        return
    history.append({"role": "user", "content": question})
    history.append({"role": "assistant", "content": reply.text, "status": reply.status, "sources": reply.sources,
                    "actions": reply.actions, "follow_ups": reply.follow_ups, "notes": reply.notes})
    if reply.focus:
        st.session_state[FOCUS_KEY] = reply.focus
    del history[:-MAX_STORED]
    st.rerun()


def render() -> None:
    page_header("AI Assistant", "Ask about your compliance requirements, tasks and documents in plain language.",
                eyebrow="Assistant", badge=status_badge("Source-backed", "info"))
    try:
        ctx = load_context(current_user_id())
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading assistant context failed")
        st.error(DB_UNAVAILABLE)
        return

    _render_status(ctx)
    if not get_settings().groq_configured:
        st.warning("The AI service is not configured (add GROQ_API_KEY to .env and restart). Questions about your "
                   "tasks, documents and assessment still work, but regulatory questions need it.")
    elif not _kb_ready():
        st.warning("The regulatory knowledge base is empty (run: python -m rag.ingest). Regulatory questions cannot be answered yet.")

    history = st.session_state.setdefault(HISTORY_KEY, [])
    if not history:
        empty_state("Ask me about your compliance",
                    "I use your business profile, your assessment, your action plan and the official sources. "
                    "Try one of these questions.", "sparkles")
        for i, question in enumerate(suggested_questions(ctx)):
            secondary_button(question, key=f"asst_sug_{i}", on_click=_queue, args=(question,))
    else:
        top = st.columns([4, 1])[1]
        with top:
            secondary_button("Clear conversation", key="asst_clear", icon_name=":material/delete:", on_click=_clear)
    for i, msg in enumerate(history):
        _render_message(msg, i, i == len(history) - 1)

    typed = st.chat_input("Ask a question about your compliance...", max_chars=500, key="asst_input")
    question = st.session_state.pop(PENDING_KEY, None) or typed
    if question:
        if sum(1 for m in history if m["role"] == "user") >= MAX_QUESTIONS:
            st.warning("You have reached the question limit for this session. Please clear the conversation to continue.")
        else:
            _handle(question, ctx, history)