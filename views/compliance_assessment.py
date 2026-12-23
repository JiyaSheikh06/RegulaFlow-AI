"""Compliance Assessment: runs the Requirement Discovery Agent and shows the results."""
from __future__ import annotations

import logging
from collections import Counter
from html import escape

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from agents.schemas import (
    NEEDS_VERIFICATION, STATUS_CONDITIONAL, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE,
    STATUS_ORDER, STATUS_VERIFY, VERIFIED, profile_fields,
)
from core.assessment_service import load_latest_assessment, save_assessment
from core.auth import current_user_id
from core.business_service import load_business
from core.config import get_settings
from core.constants import BUSINESS_CATEGORIES, BUSINESS_STRUCTURES, OPERATING_STATUSES
from core.coverage import coverage_message, coverage_status
from core.database import DatabaseNotConfigured
from core.navigation import set_current_page
from ui.components import (
    demo_banner, empty_state, metric_card, page_header, primary_button, render_html,
    secondary_button, section_title, simple_table, status_badge,
)

logger = logging.getLogger(__name__)

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
FLASH_KEY = "as_flash"

TONES = {
    STATUS_MANDATORY: "danger", STATUS_CONDITIONAL: "info", STATUS_VERIFY: "warning",
    STATUS_INFO: "neutral", STATUS_NOT_APPLICABLE: "neutral",
}
MEANINGS = [
    (STATUS_MANDATORY, "A cited source states a duty that applies to this kind of business."),
    (STATUS_CONDITIONAL, "A cited source states a duty that depends on the conditions listed."),
    (STATUS_VERIFY, "Evidence is missing, unclear or flagged. Please confirm with the authority."),
    (STATUS_INFO, "Background, powers of an authority or recommendations. No direct duty found."),
    (STATUS_NOT_APPLICABLE, "A cited source limits the rule to something your profile is not."),
]


# ------------------------------------------------------------ helpers
def _kb_ready() -> bool:
    from rag.store import get_collection  # imported here so the app starts quickly

    collection = get_collection()
    return collection is not None and collection.count() > 0


def _ul(items: list[str]) -> str:
    return '<ul class="rf-ul">' + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"


def _detail(label: str, body_html: str) -> None:
    render_html(f'<div class="rf-detail-label">{escape(label)}</div><div class="rf-detail-text">{body_html}</div>')


def _profile_rows(b: dict) -> list:
    return [
        ("Category", BUSINESS_CATEGORIES.get(b["business_type"], b["business_type"])),
        ("Business structure", BUSINESS_STRUCTURES.get(b["business_structure"], b["business_structure"])),
        ("Location", f'{b["city"]}, {b["province"]}'),
        ("Employees", str(b["staff_count"])),
        ("Operating status", OPERATING_STATUSES.get(b["operating_status"], b["operating_status"])),
    ]


# ------------------------------------------------------------ running the agent
def _run(owner_id, business: dict) -> None:
    from agents.requirement_agent import discover_requirements  # heavy imports, loaded on demand

    bar = st.progress(0.0, text="Starting the assessment...")

    def on_progress(i: int, total: int, name: str) -> None:
        bar.progress(min(i / total, 1.0), text=f"Checking: {name} ({min(i + 1, total)} of {total})")

    try:
        result = discover_requirements(business, progress=on_progress)
    except Exception:
        logger.exception("Assessment failed")
        bar.empty()
        st.error("Something went wrong while running the assessment. Please try again.")
        return
    bar.empty()

    if result.status in ("kb_empty", "llm_unavailable", "llm_error"):
        st.error(result.message)
        return
    try:
        save_assessment(owner_id, business["id"], result)
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Saving assessment failed")
        st.error(DB_UNAVAILABLE)
        return
    st.session_state[FLASH_KEY] = (
        "Assessment complete." if result.status == "completed"
        else "Assessment complete, but some topics could not be analysed. They are marked Needs Verification."
    )
    st.rerun()


# ------------------------------------------------------------ results
def _render_requirement(r: dict) -> None:
    label = f'{r["requirement_name"]}  ·  {r["applicability"]}' + ("  ·  Review needed" if r["needs_review"] else "")
    with st.expander(label.replace("$", "\\$")):
        verified = r["verification_status"] == VERIFIED
        badges = [
            status_badge(r["applicability"], TONES.get(r["applicability"], "neutral")),
            status_badge(r["legal_nature"], "neutral"),
            status_badge(VERIFIED if verified else NEEDS_VERIFICATION, "success" if verified else "warning"),
        ]
        if r["needs_review"]:
            badges.append(status_badge("Human review recommended", "warning"))
        render_html(" ".join(str(b) for b in badges))
        _detail("Regulatory department", escape(r["department"]))
        _detail("Why it may apply", escape(r["explanation"]))
        if r["conditions"]:
            _detail("Conditions", _ul(r["conditions"]))
        if r["required_documents"]:
            _detail("Documents named in the source", _ul(r["required_documents"]))
        else:
            _detail("Documents named in the source", "None stated in the retrieved sources.")
        if r["needs_review"]:
            demo_banner("Human review recommended: " + (r["review_reason"] or "this classification needs confirmation."))

        cited = [s for s in r["sources"] if s.get("cited")]
        related = [s for s in r["sources"] if not s.get("cited")]
        if cited:
            _detail("Supporting official sources", "")
        elif related:
            _detail("Related passages reviewed (not relied on)", "")
        for s in cited or related:
            st.markdown(
                f'**{s["label"]}: {s["title"]}** ({s["department"]}, {s["jurisdiction"]}), page {s["page"]}'
            )
            st.caption(
                f'Published: {s["publication_date"]} | Effective: {s["effective_date"]} | '
                f'Verified on: {s["verification_date"]} | Version: {s["version"]}'
            )
            render_html(f'<div class="rf-snippet">{escape(s["snippet"])}</div>')
            st.markdown(f'[Open official source]({s["source_url"].replace(")", "%29")})')


def _render_results(a: dict, business: dict) -> None:
    flash = st.session_state.pop(FLASH_KEY, None)
    if flash:
        st.success(flash)

    st.caption(f'Last assessment: {a["created_at"]:%d %b %Y, %H:%M} UTC  ·  Model: {a["model_name"] or "n/a"}')
    if a["profile_snapshot"] != profile_fields(business):
        st.warning("Your business profile has changed since this assessment. Run it again to update the results.")

    reqs = a["requirements"]
    counts = Counter(r["applicability"] for r in reqs)
    cols = st.columns(5)
    cards = [
        (STATUS_MANDATORY, "Mandatory", "shield-check", "teal"),
        (STATUS_CONDITIONAL, "Conditional", "list-checks", "green"),
        (STATUS_VERIFY, "Needs verification", "clock", "amber"),
        (STATUS_INFO, "Informational", "file-text", "neutral"),
        (STATUS_NOT_APPLICABLE, "Not applicable", "check-circle", "neutral"),
    ]
    for col, (status, label, icon_name, tone) in zip(cols, cards):
        with col:
            metric_card(label, str(counts.get(status, 0)), None, icon_name, tone)

    review = sum(1 for r in reqs if r["needs_review"])
    if review:
        st.warning(f"{review} item(s) are flagged for human review. Please confirm them with the relevant authority.")

    for note in a["notes"]:
        st.info(note)

    if a["missing_info"]:
        section_title("Information that would make this more accurate",
                      "Facts the sources depend on that are not in your profile.")
        render_html(_ul(a["missing_info"]))

    section_title("Requirements", "Open an item to see why it may apply and the official source behind it.")
    with st.expander("What do the labels mean?"):
        for status, meaning in MEANINGS:
            render_html(f"{status_badge(status, TONES[status])} {escape(meaning)}")
    shown = st.multiselect("Show", STATUS_ORDER, default=STATUS_ORDER, key="as_filter")
    for r in reqs:
        if r["applicability"] in shown:
            _render_requirement(r)


# ------------------------------------------------------------ page
def render() -> None:
    page_header(
        "Compliance Assessment",
        "Discover which regulatory requirements may apply to your business, based on official sources.",
        eyebrow="Assessment",
        badge=status_badge("AI-assisted", "info"),
    )
    owner_id = current_user_id()
    try:
        business = load_business(owner_id)
        assessment = load_latest_assessment(owner_id, business["id"]) if business else None
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading assessment failed")
        st.error(DB_UNAVAILABLE)
        return

    if business is None:
        empty_state("Complete your business profile first",
                    "The assessment uses your saved business profile. It only takes a couple of minutes.",
                    "store")
        secondary_button("Go to Business Profile", key="as_go_profile", on_click=set_current_page, args=("business_profile",))
        return

    section_title("Business used for this assessment")
    simple_table(["Item", "Details"], _profile_rows(business))
    st.caption("This tool gives guidance only, based on the official sources listed. It is not legal advice and "
               "does not certify compliance. Rules set by your local city authority are not covered.")

    if coverage_status(business["city"]) == "unsupported":
        st.warning(coverage_message(business["city"]))
        
    problems = []
    if not get_settings().groq_configured:
        problems.append("The AI service is not configured (add GROQ_API_KEY to .env and restart).")
    try:
        if not _kb_ready():
            problems.append("The regulatory knowledge base is empty (run: python -m rag.ingest).")
    except Exception:
        logger.exception("Knowledge base check failed")
        problems.append("The regulatory knowledge base could not be opened.")
    for p in problems:
        st.warning(p)

    st.write("")
    clicked = primary_button(
        "Run assessment again" if assessment else "Run assessment", key="as_run",
        icon_name=":material/play_arrow:", disabled=bool(problems),
    )
    if clicked:
        _run(owner_id, business)

    if assessment:
        _render_results(assessment, business)
    else:
        empty_state("No assessment yet",
                    "Run the assessment to see which requirements may apply to your business and why. "
                    "It can take about a minute.", "clipboard-check")