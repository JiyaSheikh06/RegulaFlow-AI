"""Sidebar menu definition and current-page state."""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

PAGE_STATE_KEY = "current_page"
DEFAULT_PAGE = "dashboard"


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    icon: str


NAV_ITEMS: list[NavItem] = [
    NavItem("dashboard", "Dashboard", ":material/dashboard:"),
    NavItem("business_profile", "Business Profile", ":material/storefront:"),
    NavItem("compliance_assessment", "Compliance Assessment", ":material/fact_check:"),
    NavItem("my_documents", "My Documents", ":material/folder_open:"),
    NavItem("action_plan", "Action Plan", ":material/checklist:"),
    NavItem("ai_assistant", "AI Assistant", ":material/auto_awesome:"),
    NavItem("settings", "Settings", ":material/settings:"),
]


def get_current_page() -> str:
    return st.session_state.get(PAGE_STATE_KEY, DEFAULT_PAGE)


def set_current_page(key: str) -> None:
    st.session_state[PAGE_STATE_KEY] = key