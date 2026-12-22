"""Pre-deployment check for Streamlit Community Cloud.

  python -m scripts.check_deployment
  python -m scripts.check_deployment --pins     print exact versions to paste into requirements.txt
"""
from __future__ import annotations

import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES: list[str] = []
WARNINGS: list[str] = []
REQUIRED = ["streamlit", "python-dotenv", "sqlalchemy", "psycopg2-binary", "bcrypt", "pydantic", "pymupdf",
            "sentence-transformers", "chromadb", "langchain-groq", "langchain-text-splitters", "pytesseract", "pillow"]
SECRET_KEYS = ["APP_ENV", "DATABASE_URL", "GROQ_API_KEY", "GROQ_MODEL"]


def ok(msg): print("PASS: " + msg)
def fail(msg): print("FAIL: " + msg); FAILURES.append(msg)
def warn(msg): print("WARN: " + msg); WARNINGS.append(msg)
def check(cond, msg): ok(msg) if cond else fail(msg)


def run_git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None


def read(rel: str) -> str:
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def print_pins() -> None:
    names = ["streamlit", "python-dotenv", "sqlalchemy", "psycopg2-binary", "bcrypt", "pydantic", "email-validator",
             "pymupdf", "sentence-transformers", "chromadb", "langchain-groq", "langchain-text-splitters", "pytesseract", "pillow"]
    print(f"# Python {sys.version.split()[0]}. Paste into requirements.txt, then test with a fresh virtual environment.")
    for name in names:
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            print(f"# {name}: not installed")
            continue
        print(f"{'pydantic[email]' if name == 'pydantic' else name}=={version}")


def check_files() -> None:
    print("\n== Files ==")
    print(f"      Python {sys.version.split()[0]}. Choose the same version on Streamlit Cloud if it offers a choice.")
    names, unpinned = set(), 0
    for line in read("requirements.txt").splitlines():
        match = re.match(r"\s*([A-Za-z0-9_.\-]+)", line)
        if match and not line.strip().startswith("#"):
            names.add(match.group(1).lower().replace("_", "-"))
            unpinned += "==" not in line
    missing = [n for n in REQUIRED if n not in names]
    check(not missing, "requirements.txt lists every package" + (f" (missing: {', '.join(missing)})" if missing else ""))
    if unpinned:
        warn(f"{unpinned} package(s) in requirements.txt are not pinned. Run: python -m scripts.check_deployment --pins")
    check("tesseract-ocr" in read("packages.txt"), "packages.txt installs Tesseract OCR for the cloud")
    example = read(".streamlit/secrets.toml.example")
    absent = [k for k in SECRET_KEYS if k not in example]
    check(not absent, "secrets.toml.example lists every secret the app reads" + (f" (missing: {', '.join(absent)})" if absent else ""))
    check((ROOT / ".streamlit" / "config.toml").exists(), ".streamlit/config.toml exists")
    check((ROOT / "app.py").exists(), "app.py exists in the repository root")

    files = run_git("ls-files", "-co", "--exclude-standard", "-z")
    if files is None or files.returncode != 0:
        warn("git is not available, so file sizes were not checked.")
        return
    biggest = sorted(((p, (ROOT / p).stat().st_size) for p in files.stdout.split("\0") if p and (ROOT / p).is_file()),
                     key=lambda item: -item[1])
    total = sum(size for _, size in biggest) / 1_048_576
    print(f"      Repository content: about {total:.0f} MB. Largest: {biggest[0][0]} ({biggest[0][1] / 1_048_576:.1f} MB)" if biggest else "")
    check(not [p for p, s in biggest if s > 100 * 1_048_576], "no file is over GitHub's 100 MB limit")
    if [p for p, s in biggest if s > 50 * 1_048_576]:
        warn("Some files are over 50 MB. Consider leaving them out of the repository.")


def check_knowledge_base() -> None:
    print("\n== Knowledge base ==")
    from rag.sources import ManifestError, load_sources
    from rag.store import get_collection

    try:
        registered = load_sources()
        ok(f"sources.json is valid ({len(registered)} documents)")
    except ManifestError as exc:
        fail("sources.json has problems: " + "; ".join(exc.problems[:3]))
        registered = []
    collection = get_collection()
    if collection is None or collection.count() == 0:
        fail("the knowledge base index is empty. Run: python -m rag.ingest")
        return
    metas = collection.get(include=["metadatas"])["metadatas"]
    titles = {m["title"] for m in metas}
    ok(f"the index holds {len(metas)} passages from {len(titles)} documents ({', '.join(sorted({m['department'] for m in metas}))})")
    absent = [d.title for d in registered if d.title not in titles]
    if absent:
        warn(f"{len(absent)} registered document(s) have no searchable passages (scanned PDFs, or ingest not re-run).")
    complete = all(all(str(m.get(k, "")).strip() for k in ("title", "department", "source_url", "jurisdiction", "page")) for m in metas)
    check(complete, "every passage carries its source information")

    index_file = "data/chroma/regulatory/chroma.sqlite3"
    if not (ROOT / index_file).exists():
        warn("The index file was not found at the expected path.")
        return
    ignored = run_git("check-ignore", "-q", index_file)
    if ignored is not None:
        check(ignored.returncode != 0, "the index is NOT ignored by git, so it will be deployed (remove data/chroma/ from .gitignore)")
        tracked = run_git("ls-files", "data/chroma")
        if tracked is not None and not tracked.stdout.strip():
            warn("The index is not committed yet. Run: git add data/chroma")
    try:
        import chromadb
        import sentence_transformers
        print(f"      chromadb {chromadb.__version__}, sentence-transformers {sentence_transformers.__version__}. "
              "Pin the same versions so the cloud can read this index.")
    except Exception:
        pass


def check_database() -> None:
    print("\n== Database ==")
    from sqlalchemy import inspect

    from core.database import DatabaseNotConfigured, check_connection, get_engine
    from db.models import Base

    state = check_connection()
    if state == "not_configured":
        warn("DATABASE_URL is not set locally, so the table check was skipped.")
        return
    check(state == "connected", "the database is reachable")
    if state != "connected":
        return
    inspector = inspect(get_engine())
    existing = set(inspector.get_table_names(schema="public"))
    for name, table in Base.metadata.tables.items():
        if name not in existing:
            fail(f"table {name} is missing. Run: python -m scripts.init_db")
            continue
        have = {c["name"] for c in inspector.get_columns(name, schema="public")}
        lacking = [c.name for c in table.columns if c.name not in have]
        check(not lacking, f"table {name} is up to date" + (f" (missing columns: {', '.join(lacking)}; run the matching ALTER TABLE SQL)" if lacking else ""))


if __name__ == "__main__":
    if "--pins" in sys.argv:
        print_pins()
        sys.exit(0)
    check_files()
    check_knowledge_base()
    check_database()
    print("\nReminders: the embedding model (about 90 MB) downloads on the first question after each cloud restart, "
          "and Supabase free projects pause when idle. Wake both before a demo.")
    print(f"\n{len(WARNINGS)} warning(s).")
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")