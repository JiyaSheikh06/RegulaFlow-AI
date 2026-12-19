"""Database engine and session handling (SQLAlchemy 2.0 + Supabase PostgreSQL)."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from core.config import get_settings

logger = logging.getLogger(__name__)


class DatabaseNotConfigured(Exception):
    """Raised when DATABASE_URL is missing."""


def _normalise_url(url: str) -> str:
    """Make sure SQLAlchemy uses the psycopg2 driver."""
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """One shared engine per server process."""
    url = get_settings().database_url
    if not url:
        raise DatabaseNotConfigured("DATABASE_URL is not set.")
    return create_engine(
        _normalise_url(url),
        pool_pre_ping=True,          # drop dead connections automatically
        pool_size=3,
        max_overflow=2,
        pool_recycle=900,
        hide_parameters=True,        # keep values out of error messages and logs
        connect_args={"sslmode": "require", "connect_timeout": 10},
    )


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def get_session() -> Iterator[Session]:
    """Commits on success, rolls back on any error, always closes."""
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_connection() -> str:
    """Returns 'connected', 'not_configured' or 'error'. Never raises."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return "connected"
    except DatabaseNotConfigured:
        return "not_configured"
    except SQLAlchemyError:
        logger.exception("Database connection check failed")
        return "error"