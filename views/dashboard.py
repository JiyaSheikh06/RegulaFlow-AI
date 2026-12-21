"""Dashboard: real, user-specific figures from the database."""
from __future__ import annotations

import logging
from html import escape

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from agents.schemas import STATUS_CONDITIONAL, STATUS_INFO, STATUS_MANDATORY, STATUS_NOT_APPLICABLE, STATUS_VERIFY
from core.auth import current_user, current_user_id
from core.config import TAGLINE
from core.dashboard_service import load_dashboard
from core.database import DatabaseNotConfigured
from core.navigation import set_current_page
from documents.dates import fmt
from planning.rules import PRIORITIES, STATUSES
from ui.components import (
    checklist, empty_state, hero_banner, metric_card, primary_button, progress_bar, render_html,
    secondary_button, section_title, simple_table, status_badge,
)

logger = logging.getLogger(__name__)

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
STATUS_TONE = {"pending": "neutral", "in_progress": "info", "under_review": "warning", "completed": "success"}
STATUS_BAR = {"pending": "neutral", "in_progress": "teal", "under_review": "amber", "completed": "green"}
PRIORITY_BAR = {"high": "red", "medium": "amber", "low": "neutral"}
PRIORITY_TONE = {"high": "danger", "medium": "warning", "low": "neutral"}
REQUIREMENT_BAR = {STATUS_MANDATORY: "red", STATUS_CONDITIONAL: "teal", STATUS_VERIFY: "amber",
                   STATUS_INFO: "neutral", STATUS_NOT_APPLICABLE: "neutral"}


def _bars(rows: list) -> None:
    """rows: (label, count, tone). Bars are drawn relative to the largest count."""
    top = max((count for _, count, _ in rows), default=0)
    if top == 0:
        st.caption("Nothing to show yet.")
        return
    html = "".join(
        f'<div class="rf-bar-row"><span class="rf-bar-label">{escape(label)}</span>'
        f'<div class="rf-bar-track"><div class="rf-bar-fill rf-bar-{tone}" style="width:{round(100 * count / top)}%"></div></div>'
        f'<span class="rf-bar-count">{count}</span></div>'
        for label, count, tone in rows
    )
    render_html(f'<div class="rf-bars">{html}</div>')


def _next_step_box(step: dict) -> None:
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        render_html(f'<div class="rf-next"><div class="rf-next-label">Next step</div>'
                    f'<div class="rf-next-text">{escape(step["message"])}</div></div>')
    with right:
        primary_button(step["label"], key="dash_next", on_click=set_current_page, args=(step["page"],))


def _metrics(s: dict) -> None:
    row1 = st.columns(4)
    cards1 = [
        ("Requirements identified", str(s["requirements_total"]), f'{s["review_items"]} flagged for review', "shield-check", "teal"),
        ("Tasks completed", str(s["completed"]), f'{s["completion_pct"]}% of your plan', "check-circle", "green"),
        ("Pending tasks", str(s["pending"]), f'{s["open_total"]} open in total', "list-checks", "amber"),
        ("Action required", str(len(s["action_required"])), "High priority, not completed", "alert-triangle", "neutral"),
    ]
    for col, card in zip(row1, cards1):
        with col:
            metric_card(*card)
    st.write("")
    row2 = st.columns(4)
    cards2 = [
        ("In progress", str(s["in_progress"]), "Tasks you have started", "clock", "teal"),
        ("Under review", str(s["under_review"]), "Tasks waiting for a check", "file-text", "amber"),
        ("Documents needing attention", str(s["documents_attention"]), f'of {s["documents_total"]} uploaded', "upload", "neutral"),
        ("Upcoming official deadlines", str(len(s["deadlines"])), "Only when a source states one", "clock", "green"),
    ]
    for col, card in zip(row2, cards2):
        with col:
            metric_card(*card)


def _charts(s: dict) -> None:
    section_title("Where things stand", "Charts built from your tasks and your latest assessment.")
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        st.markdown("**Tasks by status**")
        _bars([(STATUSES[k], s["by_status"][k], STATUS_BAR[k]) for k in STATUSES])
    with c2:
        st.markdown("**Open tasks by priority**")
        _bars([(PRIORITIES[k], s["by_priority_open"][k], PRIORITY_BAR[k]) for k in PRIORITIES])
    with c3:
        st.markdown("**Requirements by classification**")
        _bars([(label, count, REQUIREMENT_BAR[label]) for label, count in s["requirements_by_status"].items()])


def _deadline_badge(days: int):
    if days < 0:
        return status_badge("Past the official date", "danger")
    return status_badge("Today" if days == 0 else f"In {days} day{'s' if days != 1 else ''}", "warning" if days <= 7 else "info")


def _focus(s: dict) -> None:
    left, right = st.columns([3, 2], gap="large")
    with left:
        section_title("Upcoming verified deadlines", "Shown only when an official source states a date.")
        if s["deadlines"]:
            simple_table(["Task", "Official due date", "When"],
                         [(d["title"], fmt(d["due_date"]), _deadline_badge(d["days_left"])) for d in s["deadlines"]])
            st.caption("Please confirm each date on the official source. The Action Plan shows the quote.")
        else:
            st.info("No official deadlines have been found in your sources. Please check deadlines with the "
                    "relevant authority. You can add your own reminders in the Action Plan.")
        if s["reminders"]:
            st.markdown("**Your own reminders** (not official deadlines)")
            simple_table(["Task", "Your reminder"], [(r["title"], fmt(r["reminder_date"])) for r in s["reminders"]])
    with right:
        section_title("Action required", "High-priority tasks that are not completed.")
        if s["action_required"]:
            simple_table(["Task", "Status"],
                         [(t["title"], status_badge(STATUSES[t["status"]], STATUS_TONE[t["status"]]))
                          for t in s["action_required"][:5]])
            if len(s["action_required"]) > 5:
                st.caption(f'and {len(s["action_required"]) - 5} more in your Action Plan.')
        else:
            st.success("No high-priority tasks are open.")


def _activity(s: dict) -> None:
    section_title("Recent activity", "From your assessments, tasks and documents.")
    if not s["activity"]:
        st.info("Nothing has happened yet. Your activity will appear here.")
        return
    simple_table(["When (UTC)", "Activity", "Details"],
                 [(f'{a["when"]:%d %b %Y, %H:%M}', a["what"], a["detail"]) for a in s["activity"]])


def _quick_actions() -> None:
    section_title("Quick actions")
    actions = [("Business profile", "business_profile", ":material/storefront:"),
               ("Compliance assessment", "compliance_assessment", ":material/fact_check:"),
               ("Action plan", "action_plan", ":material/checklist:"),
               ("My documents", "my_documents", ":material/folder_open:"),
               ("Ask the assistant", "ai_assistant", ":material/auto_awesome:")]
    for col, (label, page, icon_name) in zip(st.columns(5), actions):
        with col:
            secondary_button(label, key=f"dash_qa_{page}", icon_name=icon_name, on_click=set_current_page, args=(page,))


def render() -> None:
    user = current_user() or {}
    first_name = (user.get("full_name") or "there").split()[0]
    try:
        data = load_dashboard(current_user_id())
    except DatabaseNotConfigured:
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading the dashboard failed")
        st.error(DB_UNAVAILABLE)
        return

    business, s = data["business"], data["summary"]
    hero_banner(
        eyebrow=f"Welcome back, {first_name}",
        title=business["name"] if business else TAGLINE,
        text="Your compliance overview, built from your saved profile, assessment, action plan and documents.",
    )

    if business is None:
        empty_state("Let's set up your business",
                    "Complete your business profile and we will build your compliance overview step by step.", "store")
        primary_button("Complete business profile", key="dash_profile", icon_name=":material/storefront:",
                       on_click=set_current_page, args=("business_profile",))
        section_title("Getting started", "Your setup checklist.")
        checklist(s["setup_steps"])
        return

    if s["stale"]:
        st.warning("Your business profile has changed since your last assessment, so some figures may be out of date.")
    _next_step_box(s["next_step"])
    st.write("")
    _metrics(s)
    st.write("")
    progress_bar(f'Plan progress: {s["completed"]} of {s["tasks_total"]} tasks completed', s["completion_pct"], "green")
    if not s["setup_complete"]:
        section_title("Getting started", "Your setup checklist.")
        checklist(s["setup_steps"])
    _charts(s)
    _focus(s)
    _activity(s)
    _quick_actions()
    st.caption("Guidance only, based on the official sources in your assessment. It is not legal advice and does "
               "not certify compliance. Rules set by your local city authority are not covered.")