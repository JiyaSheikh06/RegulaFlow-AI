"""My Documents placeholder."""
import streamlit as st

from ui.components import empty_state, form_section, page_header, status_badge


def render() -> None:
    page_header(
        "My Documents",
        "Upload your business documents for an AI-assisted review.",
        eyebrow="Documents",
        badge=status_badge("Coming soon", "info"),
    )
    with form_section(
        "Upload documents",
        "Uploads are disabled in this phase. Your documents will be kept separate from the public "
        "regulatory knowledge base.",
    ):
        st.file_uploader("Choose files", disabled=True, key="docs_uploader")
    empty_state(
        "No documents yet",
        "Documents you upload will appear here. AI-assisted review is a helpful check only. It "
        "does not certify legal compliance or confirm a document is authentic.",
        "file-text",
    )