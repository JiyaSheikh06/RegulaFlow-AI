"""AI Assistant placeholder."""
import streamlit as st

from ui.components import empty_state, page_header, status_badge


def render() -> None:
    page_header(
        "AI Assistant",
        "Ask questions about food business regulations in plain language.",
        eyebrow="Assistant",
        badge=status_badge("Coming soon", "info"),
    )
    empty_state(
        "The assistant isn't connected yet",
        "When enabled, answers will be grounded in retrieved official sources with citations. "
        "Anything that can't be confirmed will be marked Needs Verification.",
        "sparkles",
    )
    st.chat_input("The AI assistant is not available in this phase", disabled=True)