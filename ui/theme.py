"""Injects the custom CSS theme."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

_CSS_FILE = Path(__file__).parent / "styles.css"


def inject_theme() -> None:
    css = _CSS_FILE.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)