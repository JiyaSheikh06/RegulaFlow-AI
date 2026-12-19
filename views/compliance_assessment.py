"""Compliance Assessment placeholder."""
import streamlit as st

from ui.components import empty_state, feature_card, page_header, status_badge


def render() -> None:
    page_header(
        "Compliance Assessment",
        "Discover which regulatory requirements may apply to your business.",
        eyebrow="Assessment",
        badge=status_badge("Coming soon", "info"),
    )
    empty_state(
        "Assessment not available yet",
        "Once your business profile and the official regulatory knowledge base are in place, "
        "you'll be able to discover the requirements that may apply to you here.",
        "clipboard-check",
    )
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        feature_card("store", "1. Describe your business", "Answer a few simple questions about how you operate.", "teal")
    with c2:
        feature_card("sparkles", "2. AI-assisted discovery", "Requirements are matched using retrieved official sources, with citations.", "green")
    with c3:
        feature_card("alert-triangle", "3. Clear uncertainty", "Anything we can't confirm is flagged as Needs Verification.", "amber")