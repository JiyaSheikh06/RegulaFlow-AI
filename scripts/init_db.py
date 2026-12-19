"""Creates all tables in Supabase and turns on Row Level Security.

Run from the project root:  python -m scripts.init_db
Safe to run more than once: existing tables are left untouched.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from core.database import DatabaseNotConfigured, get_engine
from db.models import Base


def main() -> None:
    try:
        engine = get_engine()
        Base.metadata.create_all(engine)
        with engine.begin() as conn:
            for table in Base.metadata.tables:  # names come from our own models
                conn.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    except DatabaseNotConfigured:
        raise SystemExit("DATABASE_URL is missing. Add it to your .env file first.")
    except SQLAlchemyError as exc:
        raise SystemExit(f"Could not set up the database: {exc.__class__.__name__}. Check DATABASE_URL.")

    print("Tables ready (RLS enabled):")
    for name in Base.metadata.tables:
        print(f"  - {name}")


if __name__ == "__main__":
    main()