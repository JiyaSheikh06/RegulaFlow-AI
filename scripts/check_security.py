"""Security checks for RegulaFlow AI. It never prints a secret value.

  python -m scripts.check_security
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
THIS = "scripts/check_security.py"
FAILURES: list[str] = []
WARNINGS: list[str] = []
SKIP_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".sqlite3", ".bin", ".pptx", ".docx", ".xlsx", ".zip", ".gz", ".pkl", ".pyc"}
MAX_SCAN_BYTES = 2_000_000

PATTERNS = {
    "Groq API key": re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    "Supabase key": re.compile(r"sb_(?:publishable|secret)_[A-Za-z0-9_\-]{10,}"),
    "JWT-style token": re.compile(r"eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{10,}"),
    "Private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
DB_URL = re.compile(r"postgres(?:ql)?(?:\+\w+)?://([^:/\s\"']+):([^@\s\"']+)@")
PLACEHOLDER = re.compile(r"(?i)your|password|replace|xxx|<|\[|\*|example|\.\.\.")
CLAIMS = re.compile(r"(?i)\b100\s?%\s*(?:accurate|compliant|compliance)|fully compliant|guarantee[sd]?\b|"
                    r"government[- ]approved|certified compliant|verified authentic|legally approved")


def ok(msg: str) -> None:
    print("PASS: " + msg)


def fail(msg: str) -> None:
    print("FAIL: " + msg)
    FAILURES.append(msg)


def warn(msg: str) -> None:
    print("WARN: " + msg)
    WARNINGS.append(msg)


def check(condition: bool, msg: str) -> None:
    ok(msg) if condition else fail(msg)


def run_git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None


def project_files() -> list:
    r = run_git("ls-files", "-co", "--exclude-standard", "-z")
    return [p for p in r.stdout.split("\0") if p] if r is not None and r.returncode == 0 else []


def read(rel: str) -> str:
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


# ------------------------------------------------------------ 1. secrets and git
def check_secrets() -> None:
    print("\n== Secrets and git ==")
    inside = run_git("rev-parse", "--is-inside-work-tree")
    if inside is None or inside.returncode != 0:
        warn("This folder is not a git repository (or git is not installed), so the git checks were skipped.")
        return
    for path in (".env", ".streamlit/secrets.toml"):
        r = run_git("check-ignore", "-q", path)
        check(r is not None and r.returncode == 0, f"{path} is ignored by git")
    tracked = run_git("ls-files", "-z").stdout.split("\0")
    bad = [p for p in tracked if p == ".env" or p.endswith("secrets.toml")]
    check(not bad, "no .env or secrets.toml file is tracked by git")

    texts = {}
    for p in project_files():
        if p == THIS or Path(p).suffix.lower() in SKIP_EXT:
            continue
        try:
            if (ROOT / p).stat().st_size > MAX_SCAN_BYTES:
                continue
            texts[p] = (ROOT / p).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    findings = []
    for p, body in texts.items():
        for label, pattern in PATTERNS.items():
            if pattern.search(body):
                findings.append(f"{label} pattern in {p}")
        for m in DB_URL.finditer(body):
            if not PLACEHOLDER.search(m.group(2)):
                findings.append(f"database URL containing a password in {p}")
    check(not findings, f"no API keys, tokens or database passwords found in {len(texts)} project files")
    for line in findings[:10]:
        print("      " + line)

    env_path = ROOT / ".env"
    values = dotenv_values(env_path) if env_path.exists() else {}
    secrets = {}
    for name in ("GROQ_API_KEY", "SUPABASE_ANON_KEY"):
        if len(values.get(name) or "") >= 8:
            secrets[name] = values[name]
    if values.get("DATABASE_URL"):
        try:
            password = make_url(values["DATABASE_URL"]).password
            if password and len(password) >= 6:
                secrets["database password"] = password
        except Exception:
            warn("DATABASE_URL in .env could not be parsed.")
    if not secrets:
        warn("No secrets were found in .env, so the 'secret never committed' checks were skipped.")
    for name, secret in secrets.items():
        check(not [p for p, body in texts.items() if secret in body], f"the value of {name} does not appear in any project file")
        history = run_git("log", "--all", "--oneline", "-S" + secret)
        if history is not None and history.returncode == 0:
            leaked = bool(history.stdout.strip())
            check(not leaked, f"the value of {name} never appeared in git history")
            if leaked:
                print("      Create a NEW secret and replace it. Deleting the file does not remove it from history.")


# ------------------------------------------------------------ 2. database
def _scalar(engine, sql: str):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


def check_database() -> None:
    print("\n== Database access, passwords and private documents ==")
    from core.database import DatabaseNotConfigured, get_engine

    try:
        engine = get_engine()
        _scalar(engine, "select 1")
    except DatabaseNotConfigured:
        warn("DATABASE_URL is not set, so the database checks were skipped.")
        return
    except Exception as exc:
        warn(f"The database is not reachable ({type(exc).__name__}), so the database checks were skipped.")
        return

    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = 'public' and c.relkind = 'r'")).all()
        open_tables = sorted(name for name, enabled in rows if not enabled)
        check(bool(rows) and not open_tables, f"row-level security is on for all {len(rows)} tables"
              + (f" (missing: {', '.join(open_tables)}; run python -m scripts.init_db)" if open_tables else ""))
        with engine.connect() as conn:
            policies = conn.execute(text("select tablename, policyname from pg_policies where schemaname = 'public'")).all()
        if policies:
            warn("These RLS policies exist (please confirm they do not allow public access): "
                 + ", ".join(f"{t}.{p}" for t, p in policies))
        else:
            ok("no RLS policies grant access through Supabase's public API")
    except Exception as exc:
        warn(f"Could not read RLS status ({type(exc).__name__}).")

    try:
        columns = {c["name"] for c in inspect(engine).get_columns("users", schema="public")}
        check(not columns & {"password", "plain_password", "raw_password"}, "the users table has no plain-text password column")
        bad = _scalar(engine, r"select count(*) from users where password_hash !~ '^\$2[aby]\$[0-9]{2}\$.{53}$'")
        total = _scalar(engine, "select count(*) from users")
        check(bad == 0, f"all {total} stored passwords are bcrypt hashes")
    except Exception as exc:
        warn(f"Password storage could not be checked ({type(exc).__name__}). Is this a Supabase Auth setup?")

    integrity = {
        "every task belongs to its business owner": "select count(*) from compliance_tasks t join businesses b on b.id = t.business_id where t.owner_id <> b.owner_id",
        "every document belongs to its business owner": "select count(*) from uploaded_documents t join businesses b on b.id = t.business_id where t.owner_id <> b.owner_id",
        "every assessment belongs to its business owner": "select count(*) from compliance_assessments t join businesses b on b.id = t.business_id where t.owner_id <> b.owner_id",
        "every assessment item belongs to the assessment owner": "select count(*) from assessment_items i join compliance_assessments a on a.id = i.assessment_id where i.owner_id <> a.owner_id",
        "every stored file belongs to the document owner": "select count(*) from document_files f join uploaded_documents d on d.id = f.document_id where f.owner_id <> d.owner_id",
        "customer documents are stored in the database only": "select count(*) from uploaded_documents where storage_path not like 'database%'",
        "every uploaded document has its stored file": "select count(*) from uploaded_documents d left join document_files f on f.document_id = d.id where f.id is null",
    }
    for label, sql in integrity.items():
        try:
            check(_scalar(engine, sql) == 0, label)
        except Exception as exc:
            warn(f"Could not check '{label}' ({type(exc).__name__}). Is the Phase 5 or 6 SQL missing?")

    env = {**dotenv_values(ROOT / ".env"), **os.environ} if (ROOT / ".env").exists() else dict(os.environ)
    url, key = (env.get("SUPABASE_URL") or "").rstrip("/"), env.get("SUPABASE_ANON_KEY") or ""
    if not (url and key):
        print("SKIP: Supabase public API check (SUPABASE_URL and SUPABASE_ANON_KEY are not set).")
        return
    for table in ("users", "businesses", "uploaded_documents", "document_files"):
        request = urllib.request.Request(f"{url}/rest/v1/{table}?select=*&limit=1",
                                         headers={"apikey": key, "Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                body = response.read().decode("utf-8", errors="ignore").strip()
            check(body in ("[]", ""), f"the public API returns no rows from {table}")
        except urllib.error.HTTPError as err:
            check(err.code in (401, 403, 404), f"the public API refuses access to {table} (HTTP {err.code})")
        except Exception as exc:
            warn(f"Public API check for {table} could not run ({type(exc).__name__}).")


# ------------------------------------------------------------ 3. code and configuration
def check_code() -> None:
    print("\n== Code and configuration ==")
    for folder, pattern, label in (
        ("rag", r"^\s*(?:from|import)\s+(?:documents|core\.document_service)\b", "the regulatory index code never imports customer document code"),
        ("documents", r"chromadb|rag\.store", "the customer document code never touches ChromaDB or the regulatory index"),
    ):
        hits = [p.name for p in (ROOT / folder).glob("*.py") if re.search(pattern, p.read_text(encoding="utf-8", errors="ignore"), re.M)]
        check(not hits, label + (f" (found in {', '.join(hits)})" if hits else ""))
    service = read("core/document_service.py")
    check("chromadb" not in service and "rag." not in service, "the document service never writes to the regulatory index")
    chroma = ROOT / "data" / "chroma"
    if chroma.exists():
        check({p.name for p in chroma.iterdir()} <= {"regulatory"}, "data/chroma contains only the regulatory index")

    from documents.files import ALLOWED_EXTENSIONS, MAX_FILE_BYTES, MAX_PDF_PAGES

    check(set(ALLOWED_EXTENSIONS) == {".pdf", ".jpg", ".jpeg", ".png"}, "uploads are limited to PDF, JPG, JPEG and PNG")
    check(MAX_FILE_BYTES <= 5 * 1024 * 1024 and MAX_PDF_PAGES <= 20, "uploads are limited to 5 MB and 20 PDF pages")
    config = read(".streamlit/config.toml")
    match = re.search(r"maxUploadSize\s*=\s*(\d+)", config)
    check(bool(match) and int(match.group(1)) <= 10, "Streamlit rejects uploads over 10 MB before they reach the app")
    check(not re.search(r"enableXsrfProtection\s*=\s*false", config, re.I) and not re.search(r"enableCORS\s*=\s*false", config, re.I),
          "XSRF and CORS protection are not switched off")
    if "showErrorDetails" not in config:
        warn("config.toml has no showErrorDetails setting, so users may see technical error details.")
    database = read("core/database.py")
    check("hide_parameters=True" in database and "sslmode" in database, "database errors hide parameters and the connection requires SSL")
    if (ROOT / "core" / "security.py").exists():
        rounds = re.search(r"rounds\s*=\s*(\d+)", read("core/security.py"))
        check(bool(rounds) and int(rounds.group(1)) >= 12, "passwords are hashed with bcrypt (cost 12 or higher)")
    hits = []
    for folder in ("views", "ui"):
        for p in (ROOT / folder).glob("*.py"):
            for m in CLAIMS.finditer(p.read_text(encoding="utf-8", errors="ignore")):
                hits.append(f"{p.name}: '{m.group(0)}'")
    for m in CLAIMS.finditer(read("README.md")):
        hits.append(f"README.md: '{m.group(0)}'")
    check(not hits, "no screen or README promises accuracy, compliance, approval or authenticity")
    for h in hits[:10]:
        print("      " + h)


if __name__ == "__main__":
    check_secrets()
    check_database()
    check_code()
    print(f"\n{len(WARNINGS)} warning(s).")
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED.")
        sys.exit(1)
    print("All checks passed.")