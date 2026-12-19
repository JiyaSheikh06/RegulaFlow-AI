"""Action Plan placeholder."""
import streamlit as st

from ui.components import empty_state, feature_card, page_header, status_badge


def render() -> None:
    page_header(
        "Action Plan",
        "A personalised, step-by-step plan based on your business and its obligations.",
        eyebrow="Plan",
        badge=status_badge("Coming soon", "info"),
    )
    empty_state(
        "No action plan yet",
        "Complete your business profile and run an assessment to generate a personalised plan.",
        "list-checks",
    )
    c1, c2 = st.columns(2, gap="large")
    with c1:
        feature_card("list-checks", "Track your tasks", "Mark steps as not started, in progress or done.", "teal")
    with c2:
        feature_card("shield-check", "Grounded in sources", "Each step will point back to the official source it came from.", "amber")