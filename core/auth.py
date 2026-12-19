"""Registration, login and session helpers."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import streamlit as st
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core.database import DatabaseNotConfigured, get_session
from core.security import burn_time, hash_password, verify_password
from core.validators import LoginInput, RegisterInput, friendly_errors
from db import crud

logger = logging.getLogger(__name__)

SESSION_KEY = "auth_user"
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15

GENERIC_LOGIN_ERROR = "Incorrect email or password."
LOCKED_ERROR = "Too many failed attempts. Please try again in 15 minutes."
DB_ERROR = "We couldn't reach the database. Please try again in a moment."
NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."
DUPLICATE_EMAIL = "An account with this email already exists. Try signing in instead."


class AuthError(Exception):
    """Carries user-friendly messages only (never technical details)."""

    def __init__(self, messages):
        self.messages = [messages] if isinstance(messages, str) else list(messages)
        super().__init__("; ".join(self.messages))


def _session_user(user) -> dict:
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name}


# ------------------------------------------------------------ register
def register_user(full_name: str, email: str, password: str, confirm_password: str) -> dict:
    try:
        data = RegisterInput(
            full_name=full_name, email=email, password=password, confirm_password=confirm_password
        )
    except ValidationError as exc:
        raise AuthError(friendly_errors(exc)) from None

    password_hash = hash_password(data.password)
    try:
        with get_session() as session:
            if crud.get_user_by_email(session, data.email) is not None:
                raise AuthError(DUPLICATE_EMAIL)
            user = crud.create_user(session, data.email, data.full_name, password_hash)
            return _session_user(user)
    except AuthError:
        raise
    except IntegrityError:
        raise AuthError(DUPLICATE_EMAIL) from None
    except DatabaseNotConfigured:
        raise AuthError(NOT_CONFIGURED) from None
    except SQLAlchemyError:
        logger.exception("Registration failed")
        raise AuthError(DB_ERROR) from None


# ------------------------------------------------------------ login
def authenticate(email: str, password: str) -> dict:
    try:
        data = LoginInput(email=email, password=password)
    except ValidationError as exc:
        raise AuthError(friendly_errors(exc)) from None

    failure: Optional[str] = None
    user_data: Optional[dict] = None
    now = datetime.now(timezone.utc)

    # Note: AuthError is raised AFTER the session closes, so the failed-attempt
    # counter is committed instead of rolled back.
    try:
        with get_session() as session:
            user = crud.get_user_by_email(session, data.email)
            if user is None:
                burn_time(data.password)
                failure = GENERIC_LOGIN_ERROR
            elif user.locked_until and user.locked_until > now:
                failure = LOCKED_ERROR
            elif not verify_password(data.password, user.password_hash):
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                    user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                    user.failed_login_attempts = 0
                failure = GENERIC_LOGIN_ERROR
            elif not user.is_active:
                failure = "This account is disabled. Please contact support."
            else:
                user.failed_login_attempts = 0
                user.locked_until = None
                user.last_login_at = now
                user_data = _session_user(user)
    except DatabaseNotConfigured:
        raise AuthError(NOT_CONFIGURED) from None
    except SQLAlchemyError:
        logger.exception("Login failed")
        raise AuthError(DB_ERROR) from None

    if failure or user_data is None:
        raise AuthError(failure or GENERIC_LOGIN_ERROR)
    return user_data


# ------------------------------------------------------------ session helpers
def start_session(user: dict) -> None:
    st.session_state.clear()          # drop any state from before sign-in
    st.session_state[SESSION_KEY] = user


def logout() -> None:
    st.session_state.clear()


def is_authenticated() -> bool:
    return SESSION_KEY in st.session_state


def current_user() -> Optional[dict]:
    return st.session_state.get(SESSION_KEY)


def current_user_id() -> uuid.UUID:
    """The ONLY source of owner_id for data queries. Never take it from user input."""
    user = current_user()
    if not user:
        raise PermissionError("Not signed in.")
    return uuid.UUID(user["id"])