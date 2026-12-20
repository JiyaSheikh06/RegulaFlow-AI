"""Source register: the list of official documents allowed into the knowledge base.

Nothing is ingested unless it is listed in data/regulatory_docs/sources.json, has all
required fields, and is marked "verified": true by YOU after checking the official source.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from core.constants import SUPPORTED_CITIES
from rag.config import DOCS_DIR, MANIFEST_PATH, NOT_PROVIDED

ALLOWED_JURISDICTIONS = ["Federal", "Punjab", *SUPPORTED_CITIES]
REQUIRED_TEXT_FIELDS = ["file", "title", "department", "source_url", "jurisdiction", "verification_date"]
OPTIONAL_DATE_FIELDS = ["publication_date", "effective_date"]


class ManifestError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True)
class SourceDoc:
    file: Path
    title: str
    department: str
    source_url: str
    jurisdiction: str
    publication_date: str
    effective_date: str
    verification_date: str
    version: str


def _text(entry: dict, key: str) -> str:
    value = entry.get(key)
    return value.strip() if isinstance(value, str) else ""


def _date_problem(label: str, value: str, optional: bool) -> Optional[str]:
    if optional and value in ("", NOT_PROVIDED):
        return None
    try:
        date.fromisoformat(value)
    except ValueError:
        extra = f' or "{NOT_PROVIDED}"' if optional else ""
        return f"{label} must be written as YYYY-MM-DD{extra}."
    return None


def validate_entry(entry, position: int, docs_dir: Path) -> tuple[Optional[SourceDoc], list[str]]:
    if not isinstance(entry, dict):
        return None, [f"Entry {position}: must be an object."]

    prefix = f"Entry {position} ({_text(entry, 'file') or '?'}): "
    problems: list[str] = []

    for key in REQUIRED_TEXT_FIELDS:
        if not _text(entry, key):
            problems.append(f'{prefix}"{key}" is required.')
    for key, value in entry.items():
        if isinstance(value, str) and "REPLACE_" in value:
            problems.append(f'{prefix}"{key}" still contains a REPLACE_ placeholder.')
    if entry.get("verified") is not True:
        problems.append(f'{prefix}"verified" must be true. Set it only after you have checked the official source.')

    file_name = _text(entry, "file")
    path = docs_dir / file_name
    if file_name:
        parts = Path(file_name.replace("\\", "/")).parts
        if ".." in parts or Path(file_name).is_absolute() or not file_name.lower().endswith(".pdf"):
            problems.append(f'{prefix}"file" must be a PDF path inside the regulatory_docs folder (no "..").')
        elif not path.is_file():
            problems.append(f"{prefix}file not found in {docs_dir.name}/.")

    url = _text(entry, "source_url")
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            problems.append(f'{prefix}"source_url" must be a full web address starting with https://.')

    jurisdiction = _text(entry, "jurisdiction")
    if jurisdiction and jurisdiction not in ALLOWED_JURISDICTIONS:
        problems.append(f'{prefix}"jurisdiction" must be one of: {", ".join(ALLOWED_JURISDICTIONS)}.')

    verification = _text(entry, "verification_date")
    if verification:
        msg = _date_problem(f'{prefix}"verification_date"', verification, optional=False)
        if msg:
            problems.append(msg)
        elif date.fromisoformat(verification) > date.today():
            problems.append(f'{prefix}"verification_date" cannot be in the future.')

    optional_dates = {}
    for key in OPTIONAL_DATE_FIELDS:
        value = _text(entry, key) or NOT_PROVIDED
        msg = _date_problem(f'{prefix}"{key}"', value, optional=True)
        if msg:
            problems.append(msg)
        optional_dates[key] = value

    if problems:
        return None, problems

    return (
        SourceDoc(
            file=path,
            title=_text(entry, "title"),
            department=_text(entry, "department"),
            source_url=url,
            jurisdiction=jurisdiction,
            publication_date=optional_dates["publication_date"],
            effective_date=optional_dates["effective_date"],
            verification_date=verification,
            version=_text(entry, "version") or NOT_PROVIDED,
        ),
        [],
    )


def load_sources(manifest_path: Path = MANIFEST_PATH, docs_dir: Path = DOCS_DIR) -> list[SourceDoc]:
    """Returns the validated documents, or raises ManifestError listing EVERY problem."""
    if not manifest_path.exists():
        raise ManifestError([
            f"{manifest_path.name} was not found. Copy sources.example.json to sources.json "
            "and fill it in with your verified official documents."
        ])
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError([f"{manifest_path.name} is not valid JSON (problem near line {exc.lineno})."]) from None

    entries = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ManifestError([f'{manifest_path.name} must contain a non-empty "sources" list.'])

    docs: list[SourceDoc] = []
    problems: list[str] = []
    seen: set[str] = set()
    for position, entry in enumerate(entries, start=1):
        doc, errs = validate_entry(entry, position, docs_dir)
        problems.extend(errs)
        if doc:
            if doc.file.name in seen:
                problems.append(f"{doc.file.name} is listed more than once.")
            seen.add(doc.file.name)
            docs.append(doc)
    if problems:
        raise ManifestError(problems)
    return docs

def unlisted_pdfs(docs: list[SourceDoc], docs_dir: Path = DOCS_DIR) -> list[str]:
    listed = {d.file.resolve() for d in docs}
    return sorted(
        str(p.relative_to(docs_dir)) for p in docs_dir.rglob("*.pdf") if p.resolve() not in listed
    )