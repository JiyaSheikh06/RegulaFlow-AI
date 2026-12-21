"""Action Plan: generates, filters and tracks the user's compliance tasks."""
from __future__ import annotations

import logging
import uuid
from datetime import date
from html import escape

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from agents.schemas import profile_fields
from core.assessment_service import load_latest_assessment
from core.auth import current_user_id
from core.business_service import load_business
from core.config import get_settings
from core.database import DatabaseNotConfigured
from core.navigation import set_current_page
from core.plan_service import PlanError, generate_plan, load_plan, remove_task, save_task_notes, set_task_status
from documents.dates import fmt
from planning.rules import PRIORITIES, STATUSES
from ui.components import (
    empty_state, loading_state, metric_card, page_header, primary_button, progress_bar, render_html,
    secondary_button, section_title, status_badge,
)

logger = logging.getLogger(__name__)

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
FLASH_KEY, ERROR_KEY, CONFIRM_KEY = "plan_flash", "plan_error", "plan_confirm_remove"
PRIORITY_TONE = {"high": "danger", "medium": "warning", "low": "neutral"}
STATUS_TONE = {"pending": "neutral", "in_progress": "info", "under_review": "warning", "completed": "success"}


# ------------------------------------------------------------ helpers
def _ul(items: list) -> str:
    return '<ul class="rf-ul">' + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>"


def _detail(label: str, body_html: str) -> None:
    render_html(f'<div class="rf-detail-label">{escape(label)}</div><div class="rf-detail-text">{body_html}</div>')


def _on_status_change(task_id: str) -> None:
    new_status = st.session_state.get(f"plan_status_{task_id}")
    try:
        set_task_status(current_user_id(), uuid.UUID(task_id), new_status)
    except (SQLAlchemyError, LookupError, ValueError):
        logger.exception("Status update failed")
        st.session_state[ERROR_KEY] = "The status could not be saved. Please try again."


# ------------------------------------------------------------ generate
def _render_generate(owner_id, business: dict, assessment, tasks: list) -> None:
    if assessment:
        st.caption(f'Based on your Compliance Assessment from {assessment["created_at"]:%d %b %Y, %H:%M} UTC.')
        if assessment["profile_snapshot"] != profile_fields(business):
            st.warning("Your business profile has changed since this assessment. Run the Compliance Assessment "
                       "again so your plan matches your current profile.")
    ai_ok = get_settings().groq_configured
    use_ai = st.checkbox(
        "Use AI to word the tasks in plain language", value=ai_ok, disabled=not ai_ok, key="plan_use_ai",
        help="Only the wording of an existing sentence is sent to our AI provider, Groq. It cannot add tasks, "
             "change priorities or set dates. Unticked uses the standard wording.",
    )
    st.caption("Updating your plan keeps your statuses, notes and reminders. Nothing is ever marked Completed automatically.")
    if primary_button("Update action plan" if tasks else "Generate action plan", key="plan_generate",
                      icon_name=":material/auto_awesome:", disabled=assessment is None):
        try:
            with loading_state("Building your action plan..."):
                result = generate_plan(owner_id, use_ai)
        except PlanError as err:
            st.error(str(err))
        except DatabaseNotConfigured:
            st.error(DB_NOT_CONFIGURED)
        except SQLAlchemyError:
            logger.exception("Generating the plan failed")
            st.error(DB_UNAVAILABLE)
        except Exception:
            logger.exception("Generating the plan failed")
            st.error("Something went wrong while building the plan. Please try again.")
        else:
            st.session_state[FLASH_KEY] = (
                f'Action plan updated: {result["created"]} new, {result["updated"]} refreshed, '
                f'{result["retired"]} no longer in the plan.', result["notes"])
            st.rerun()


# ------------------------------------------------------------ overview and filters
def _render_overview(current: list) -> None:
    total = len(current)
    done = sum(1 for t in current if t["status"] == "completed")
    active = sum(1 for t in current if t["status"] in ("in_progress", "under_review"))
    open_high = sum(1 for t in current if t["priority"] == "high" and t["status"] != "completed")
    cols = st.columns(4)
    with cols[0]:
        metric_card("Tasks in plan", str(total), None, "list-checks", "teal")
    with cols[1]:
        metric_card("Completed", str(done), None, "check-circle", "green")
    with cols[2]:
        metric_card("In progress or review", str(active), None, "clock", "amber")
    with cols[3]:
        metric_card("High priority open", str(open_high), None, "alert-triangle", "neutral")
    st.write("")
    progress_bar(f"{done} of {total} tasks completed", round(100 * done / total) if total else 0, "green")


def _filter(current: list) -> list:
    departments = sorted({t["department"] for t in current if t["department"] and t["department"] != "Not determined"})
    c1, c2, c3 = st.columns(3)
    with c1:
        statuses = st.multiselect("Status", list(STATUSES), default=list(STATUSES), format_func=STATUSES.get, key="plan_f_status")
    with c2:
        priorities = st.multiselect("Priority", list(PRIORITIES), default=list(PRIORITIES), format_func=PRIORITIES.get, key="plan_f_priority")
    with c3:
        department = st.selectbox("Department", ["All", *departments], key="plan_f_dept")
    return [t for t in current if t["status"] in statuses and t["priority"] in priorities
            and (department == "All" or t["department"] == department)]


# ------------------------------------------------------------ one task
def _render_sources(t: dict) -> None:
    cited = [s for s in t["sources"] if s.get("cited")]
    shown = cited or t["sources"]
    if not shown:
        _detail("Supporting source", "This task comes from your uploaded document or from a topic our sources do "
                                     "not cover. No official source applies directly.")
        return
    _detail("Supporting official sources" if cited else "Related passages reviewed (not relied on)", "")
    for s in shown:
        st.markdown(f'**{s["title"]}** ({s["department"]}, {s["jurisdiction"]}), page {s["page"]}')
        st.caption(f'Published: {s["publication_date"]} | Effective: {s["effective_date"]} | '
                   f'Verified on: {s["verification_date"]} | Version: {s["version"]}')
        render_html(f'<div class="rf-snippet">{escape(s["snippet"])}</div>')
        st.markdown(f'[Open official source]({s["source_url"].replace(")", "%29")})')


def _render_task_details(owner_id, t: dict) -> None:
    for paragraph in [p for p in t["description"].split("\n\n") if p.strip()]:
        render_html(f'<div class="rf-detail-text rf-task-para">{escape(paragraph)}</div>')
    _detail("Why this priority", escape(t["priority_reason"] or "Not recorded."))
    related = t["related_requirement"] + (f' ({t["applicability"]})' if t["applicability"] else "")
    _detail("Related requirement", escape(related or "None"))
    _detail("Regulatory department", escape(t["department"] or "Not determined"))
    _detail("Required documents", _ul(t["required_documents"]) if t["required_documents"]
            else "None named in the retrieved sources.")
    if t["due_date"]:
        _detail("Official due date", escape(fmt(t["due_date"])) + "<br>" + escape(t["due_date_evidence"])
                + "<br>Please confirm the date on the official source.")
    else:
        _detail("Due date", "No official deadline is stated in our sources. You can add your own reminder below. "
                            "A reminder is not an official deadline.")
    if t["needs_review"]:
        st.warning("Human review recommended: " + (t["review_reason"] or "please confirm this with the relevant authority."))
    _render_sources(t)

    tid = t["id"]
    with st.form(f"plan_form_{tid}", border=False):
        reminder = st.date_input("Your own reminder date (optional)", value=t["reminder_date"], min_value=date(2000, 1, 1),
                                 max_value=date(2100, 12, 31), format="DD/MM/YYYY", key=f"plan_rem_{tid}")
        notes = st.text_area("Your notes (optional)", value=t["notes"], max_chars=1000, key=f"plan_notes_{tid}")
        saved = st.form_submit_button("Save notes and reminder")
    if saved:
        try:
            save_task_notes(owner_id, uuid.UUID(tid), reminder, notes)
        except PlanError as err:
            st.error(str(err))
        except (SQLAlchemyError, LookupError):
            logger.exception("Saving task notes failed")
            st.error(DB_UNAVAILABLE)
        else:
            st.session_state[FLASH_KEY] = ("Your notes and reminder were saved.", [])
            st.rerun()


def _render_task(owner_id, t: dict) -> None:
    badges = [status_badge(f'{PRIORITIES[t["priority"]]} priority', PRIORITY_TONE[t["priority"]]),
              status_badge(STATUSES[t["status"]], STATUS_TONE[t["status"]])]
    if t["needs_review"]:
        badges.append(status_badge("Human review recommended", "warning"))
    if t["due_date"]:
        badges.append(status_badge(f'Official due date: {fmt(t["due_date"])}', "info"))
    elif t["reminder_date"]:
        badges.append(status_badge(f'Your reminder: {fmt(t["reminder_date"])}', "neutral"))
    with st.container(key=f'rftask-{t["priority"]}-{t["id"]}'):
        render_html(f'<div class="rf-task-title">{escape(t["title"])}</div>'
                    f'<div class="rf-task-badges">{" ".join(str(b) for b in badges)}</div>')
        c1, c2 = st.columns([1, 2.2])
        with c1:
            st.selectbox("Status", list(STATUSES), index=list(STATUSES).index(t["status"]), format_func=STATUSES.get,
                         key=f'plan_status_{t["id"]}', on_change=_on_status_change, args=(t["id"],))
        with c2:
            meta = t["related_requirement"] + (f' · {t["department"]}' if t["department"] else "")
            render_html(f'<div class="rf-task-meta">{escape(meta)}</div>')
        with st.expander("Details, documents and sources"):
            _render_task_details(owner_id, t)


# ------------------------------------------------------------ tasks no longer in the plan
def _render_retired(owner_id, old: list) -> None:
    if not old:
        return
    with st.expander(f"Tasks no longer in your latest plan ({len(old)})"):
        st.caption("These came from an earlier plan. They are kept so you do not lose your progress or notes. "
                   "You can remove them yourself.")
        for t in old:
            c1, c2, c3 = st.columns([4, 1.5, 1.2])
            with c1:
                st.markdown(t["title"].replace("$", "\\$"))
            with c2:
                render_html(str(status_badge(STATUSES[t["status"]], STATUS_TONE[t["status"]])))
            with c3:
                if secondary_button("Remove", key=f'plan_rm_{t["id"]}'):
                    st.session_state[CONFIRM_KEY] = t["id"]
            if st.session_state.get(CONFIRM_KEY) == t["id"]:
                st.warning("Remove this task and your notes permanently? This cannot be undone.")
                y, n, _ = st.columns([1, 1, 3])
                with y:
                    yes = primary_button("Yes, remove", key=f'plan_rm_yes_{t["id"]}')
                with n:
                    no = secondary_button("Cancel", key=f'plan_rm_no_{t["id"]}')
                if yes:
                    try:
                        remove_task(owner_id, uuid.UUID(t["id"]))
                    except (PlanError, LookupError, SQLAlchemyError):
                        logger.exception("Removing a task failed")
                        st.error(DB_UNAVAILABLE)
                    else:
                        st.session_state.pop(CONFIRM_KEY, None)
                        st.rerun()
                if no:
                    st.session_state.pop(CONFIRM_KEY, None)
                    st.rerun()


# ------------------------------------------------------------ page
def render() -> None:
    page_header("Action Plan", "A step-by-step plan based on your business, your assessment and your documents.",
                eyebrow="Plan", badge=status_badge("AI-assisted", "info"))

    flash = st.session_state.pop(FLASH_KEY, None)
    if flash:
        st.success(flash[0])
        for note in flash[1]:
            st.info(note)
    error = st.session_state.pop(ERROR_KEY, None)
    if error:
        st.error(error)

    owner_id = current_user_id()
    try:
        business = load_business(owner_id)
        assessment = load_latest_assessment(owner_id, business["id"]) if business else None
        tasks = load_plan(owner_id, business["id"]) if business else []
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading the plan failed")
        st.error(DB_UNAVAILABLE)
        return

    if business is None:
        empty_state("Complete your business profile first", "Your action plan is built from your business profile.", "store")
        secondary_button("Go to Business Profile", key="plan_go_profile", on_click=set_current_page, args=("business_profile",))
        return
    if assessment is None and not tasks:
        empty_state("Run the Compliance Assessment first",
                    "Your action plan is built from the requirements found in your assessment.", "clipboard-check")
        secondary_button("Go to Compliance Assessment", key="plan_go_assessment",
                         on_click=set_current_page, args=("compliance_assessment",))
        return

    _render_generate(owner_id, business, assessment, tasks)
    current = [t for t in tasks if t["is_current"]]
    if not tasks:
        empty_state("No action plan yet", "Click Generate action plan to turn your assessment into tasks you can track.", "list-checks")
        return

    if current:
        st.write("")
        _render_overview(current)
        section_title("Your tasks", "Change a status any time. Due dates appear only when an official source states one.")
        shown = _filter(current)
        if not shown:
            st.info("No tasks match these filters.")
        for priority in PRIORITIES:
            group = sorted((t for t in shown if t["priority"] == priority),
                           key=lambda t: (t["status"] == "completed", t["area"], t["title"].casefold()))
            if group:
                section_title(f"{PRIORITIES[priority]} priority ({len(group)})")
                for t in group:
                    _render_task(owner_id, t)
    else:
        st.info("None of your saved tasks are in the latest plan.")
    _render_retired(owner_id, [t for t in tasks if not t["is_current"]])
    st.caption("This plan is guidance only, based on the official sources listed. It is not legal advice and does "
               "not certify compliance. Rules set by your local city authority are not covered.")