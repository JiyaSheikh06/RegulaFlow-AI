"""Dashboard shell. EVERY value here is demo data and is labelled as such."""
from core.auth import current_user
import streamlit as st

from core.config import TAGLINE
from ui.components import (
    checklist,
    demo_banner,
    hero_banner,
    metric_card,
    progress_bar,
    section_title,
    simple_table,
    status_badge,
)


def render() -> None:
    user = current_user() or {}
    first_name = (user.get("full_name") or "there").split()[0]
    hero_banner(
        eyebrow=f"Welcome back, {first_name}",
        title=TAGLINE,
        text=(
            "Understand your regulatory obligations, track what needs doing, and keep your "
            "food business organised, all in one place."
        ),
    )
    demo_banner(
        "Demo data: all numbers, tasks and categories below are placeholders for layout preview "
        "only. They are not real compliance results or regulatory information. Real requirements "
        "will come from verified official sources in a later phase."
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        metric_card("Readiness score", "68%", "Sample value", "shield-check", "teal", demo=True)
    with c2:
        metric_card("Open tasks", "7", "Sample value", "list-checks", "amber", demo=True)
    with c3:
        metric_card("Documents reviewed", "4", "Sample value", "file-text", "green", demo=True)
    with c4:
        metric_card("Needs Verification", "3", "Sample value", "clock", "neutral", demo=True)

    left, right = st.columns([3, 2], gap="large")
    with left:
        section_title("Upcoming actions", "Example of how your task list will look.", demo=True)
        simple_table(
            ["Task", "Priority", "Status"],
            [
                ("Complete your business profile", status_badge("High"), status_badge("Not started")),
                ("Run your first compliance assessment", status_badge("High"), status_badge("Not started")),
                ("Upload a business document", status_badge("Medium"), status_badge("In progress")),
                ("Confirm an unverified requirement", status_badge("Medium"), status_badge("Needs Verification")),
                ("Review your action plan", status_badge("Low"), status_badge("Done")),
            ],
        )
    with right:
        section_title("Getting started", "Your setup checklist.", demo=True)
        checklist(
            [
                ("Complete business profile", False),
                ("Run compliance assessment", False),
                ("Upload key documents", False),
                ("Review your action plan", False),
            ]
        )

    section_title(
        "Readiness by area",
        "Category names are illustrative placeholders, to be replaced by verified requirements.",
        demo=True,
    )
    col_a, col_b = st.columns(2, gap="large")
    with col_a:
        progress_bar("Area A", 80, "green")
        progress_bar("Area B", 55, "teal")
        progress_bar("Area C", 35, "amber")
    with col_b:
        progress_bar("Area D", 70, "teal")
        progress_bar("Area E", 20, "amber")