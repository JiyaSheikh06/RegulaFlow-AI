"""Prints WHY the database connection fails. Never prints the password."""
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from core.config import get_settings
from core.database import _normalise_url, get_engine


def main() -> None:
    raw = get_settings().database_url
    if not raw:
        raise SystemExit("DATABASE_URL is empty. Check your .env file.")

    try:
        url = make_url(_normalise_url(raw))
    except Exception:
        raise SystemExit(
            "DATABASE_URL format is invalid. Check for spaces, quotes, "
            "[ ] brackets, or special characters in the password."
        )

    print("Host    :", url.host)
    print("Port    :", url.port)
    print("User    :", url.username)
    print("Database:", url.database)
    print("Password length:", len(url.password or ""))

    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        print("\nOK: connection works.")
    except SQLAlchemyError as exc:
        print("\nFAILED:", type(exc).__name__)
        print(str(getattr(exc, "orig", exc)).strip())


if __name__ == "__main__":
    main()