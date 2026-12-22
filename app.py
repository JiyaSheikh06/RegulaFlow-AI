"""RegulaFlow AI: Streamlit entry point. Run with: streamlit run app.py"""
import logging

import streamlit as st

from core.config import APP_NAME, TAGLINE

# Must be the first Streamlit command
st.set_page_config(
    page_title=f"{APP_NAME} | {TAGLINE}",
    page_icon="🍽️",
    layout="wide",
    initial_sidebar_state="expanded",
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "httpcore", "urllib3", "chromadb", "sentence_transformers"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("regulaflow")

from core.auth import is_authenticated  # noqa: E402
from core.navigation import DEFAULT_PAGE, get_current_page  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402
from ui.theme import inject_theme  # noqa: E402
from views import (  # noqa: E402
    action_plan,
    ai_assistant,
    business_profile,
    compliance_assessment,
    dashboard,
    login,
    my_documents,
)
from views import settings as settings_page  # noqa: E402

PAGES = {
    "dashboard": dashboard.render,
    "business_profile": business_profile.render,
    "compliance_assessment": compliance_assessment.render,
    "my_documents": my_documents.render,
    "action_plan": action_plan.render,
    "ai_assistant": ai_assistant.render,
    "settings": settings_page.render,
}

inject_theme()

# ---- Authentication gate: nothing below runs unless someone is signed in ----
if not is_authenticated():
    login.render()
    st.stop()

render_sidebar()
page = get_current_page()
try:
    PAGES.get(page, PAGES[DEFAULT_PAGE])()
except Exception:  # st.rerun() and st.stop() are not caught here
    logger.exception("Unhandled error on page %s", page)
    st.error("Something went wrong on this page. Please try again, or go back to the Dashboard. "
             "If it keeps happening, please tell the team.")