"""Password hashing with bcrypt. Plain-text passwords are never stored or logged."""
from __future__ import annotations

from functools import lru_cache

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("timing-equaliser-not-a-real-password")


def burn_time(password: str) -> None:
    """Login for an unknown email still costs one bcrypt check, so response time
    doesn't reveal whether an account exists."""
    verify_password(password, _dummy_hash())