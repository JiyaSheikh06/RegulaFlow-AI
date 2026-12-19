"""Sign-in and registration page, shown when nobody is signed in."""
import streamlit as st

from core.auth import AuthError, authenticate, register_user, start_session
from core.config import APP_NAME, TAGLINE
from ui.components import loading_state, render_html
from ui.icons import icon


def _show_errors(err: AuthError) -> None:
    if len(err.messages) == 1:
        st.error(err.messages[0])
    else:
        st.error("\n".join(f"- {m}" for m in err.messages))


def _sign_in_form() -> None:
    with st.form("sign_in_form", border=False):
        email = st.text_input("Email address", key="si_email", placeholder="you@yourbusiness.com")
        password = st.text_input("Password", type="password", key="si_password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        try:
            with loading_state("Signing you in..."):
                user = authenticate(email, password)
        except AuthError as err:
            _show_errors(err)
        else:
            start_session(user)
            st.rerun()


def _register_form() -> None:
    with st.form("register_form", border=False):
        full_name = st.text_input("Full name", key="reg_name", placeholder="Your name")
        email = st.text_input("Email address", key="reg_email", placeholder="you@yourbusiness.com")
        password = st.text_input("Password", type="password", key="reg_password",
                                 help="At least 8 characters, with letters and numbers.")
        confirm = st.text_input("Confirm password", type="password", key="reg_confirm")
        submitted = st.form_submit_button("Create account", type="primary")
    if submitted:
        try:
            with loading_state("Creating your account..."):
                user = register_user(full_name, email, password, confirm)
        except AuthError as err:
            _show_errors(err)
        else:
            start_session(user)
            st.rerun()


def render() -> None:
    _, centre, _ = st.columns([1, 1.25, 1])
    with centre:
        render_html(
            f"""
            <div class="rf-auth-brand">
              <div class="rf-logo">{icon("chef-hat", 28)}</div>
              <div class="rf-auth-title">{APP_NAME}</div>
              <div class="rf-auth-tag">{TAGLINE}</div>
            </div>
            """
        )
        with st.container(key="rfauth-card"):
            tab_in, tab_up = st.tabs(["Sign in", "Create account"])
            with tab_in:
                _sign_in_form()
            with tab_up:
                _register_form()
        render_html(
            '<div class="rf-auth-foot">RegulaFlow AI provides guidance only. '
            "It does not certify legal compliance.</div>"
        )