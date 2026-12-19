"""Settings: app info, configuration status and a UI component gallery."""
import time

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from core.auth import current_user, current_user_id
from core.database import DatabaseNotConfigured, check_connection, get_session
from db import crud

from core.config import APP_NAME, APP_VERSION, get_settings
from ui.components import (
    empty_state,
    form_section,
    loading_state,
    page_header,
    primary_button,
    render_html,
    secondary_button,
    section_title,
    simple_table,
    skeleton_cards,
    status_badge,
)


def render() -> None:
    settings = get_settings()
    page_header("Settings", "Application information and configuration status.", eyebrow="Account")

    user = current_user()
    try:
        with get_session() as session:
            business_count = str(crud.count_businesses(session, current_user_id()))
    except (SQLAlchemyError, DatabaseNotConfigured):
        business_count = "Unavailable"

    section_title("Your account")
    simple_table(
        ["Item", "Value"],
        [
            ("Name", user["full_name"]),
            ("Email", user["email"]),
            ("Businesses saved", business_count),
        ],
    )

    section_title("Application")
    simple_table(
        ["Item", "Value"],
        [
            ("Application", APP_NAME),
            ("Version", APP_VERSION),
            ("Environment", settings.app_env),
        ],
    )

    db_state = check_connection()
    db_badge = {
        "connected": status_badge("Connected", "success"),
        "not_configured": status_badge("Not configured", "neutral"),
        "error": status_badge("Connection failed", "danger"),
    }[db_state]
    db_note = {
        "connected": "Supabase PostgreSQL is reachable.",
        "not_configured": "Add DATABASE_URL to .env and restart.",
        "error": "Check DATABASE_URL, then restart the app.",
    }[db_state]

    section_title("Connections", "Status only. Secret values are never displayed.")
    simple_table(
        ["Service", "Status", "Note"],
        [
            ("Database (Supabase)", db_badge, db_note),
            (
                "AI provider (Groq)",
                status_badge("Configured" if settings.groq_configured else "Not configured"),
                "Not used yet. Connected in a later phase.",
            ),
        ],
    )

    section_title("UI component gallery", "A quick reference for the design system.")
    with st.expander("Show components", expanded=False):
        st.markdown("**Status badges**")
        render_html(
            " ".join(
                str(status_badge(label, tone))
                for label, tone in [
                    ("Done", "success"),
                    ("In progress", "info"),
                    ("Needs Verification", "warning"),
                    ("High", "danger"),
                    ("Not started", "neutral"),
                ]
            )
        )

        st.markdown("**Buttons**")
        b1, b2, _ = st.columns([1, 1, 3])
        with b1:
            primary_button("Primary", key="gal_primary")
        with b2:
            secondary_button("Secondary", key="gal_secondary")

        with form_section("Form section", "A titled card for grouping fields."):
            st.text_input("Example field", key="gal_field")

        st.markdown("**Empty state**")
        empty_state("Nothing here yet", "This is how empty areas will look.")

        st.markdown("**Loading states**")
        if secondary_button("Simulate loading", key="gal_loading", icon_name=":material/hourglass_empty:"):
            with loading_state("Preparing preview..."):
                time.sleep(1.5)
            st.success("Finished.")
        skeleton_cards(3, 3)