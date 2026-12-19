"""Branded sidebar with navigation."""
from __future__ import annotations

from html import escape

import streamlit as st

from core.config import APP_NAME, APP_VERSION, TAGLINE
from core.navigation import NAV_ITEMS, get_current_page, set_current_page
from ui.components import render_html
from ui.icons import icon


def render_sidebar() -> None:
    current = get_current_page()
    with st.sidebar:
        render_html(
            f"""
            <div class="rf-brand">
              <div class="rf-logo">{icon("chef-hat", 22)}</div>
              <div>
                <div class="rf-brand-name">{escape(APP_NAME)}</div>
                <div class="rf-brand-tag">{escape(TAGLINE)}</div>
              </div>
            </div>
            <div class="rf-nav-label">Menu</div>
            """
        )
        for item in NAV_ITEMS:
            st.button(
                item.label,
                key=f"nav_{item.key}",
                icon=item.icon,
                type="primary" if item.key == current else "secondary",
                on_click=set_current_page,
                args=(item.key,),
            )
        render_html(
            f"""
            <div class="rf-sidebar-note">
              <strong>Demo mode</strong><br>
              No account or business data is connected yet.<br>Version {escape(APP_VERSION)}
            </div>
            """
        )