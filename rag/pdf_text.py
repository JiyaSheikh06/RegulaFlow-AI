"""PDF text extraction (PyMuPDF) and cleaning."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf

_PAGE_NUMBER = re.compile(r"(?i)(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?")
_HYPHEN_BREAK = re.compile(r"([^\W\d_])-\n([^\W\d_])")
_SOFT_WRAP = re.compile(r"(?<![.:;?!\n])\n(?!\n)")


def extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Returns (page_number, raw_text) for every page. Page numbers start at 1."""
    pages = []
    with pymupdf.open(pdf_path) as doc:
        for number, page in enumerate(doc, start=1):
            pages.append((number, page.get_text("text", sort=True)))
    return pages


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\x00", "").replace("\u00ad", "")
    text = _HYPHEN_BREAK.sub(r"\1\2", text)           # re-join words split across lines
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if not _PAGE_NUMBER.fullmatch(ln)]
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+", " ", text)
    text = _SOFT_WRAP.sub(" ", text)                  # join lines broken mid-sentence
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_pages(pages: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Cleans each page, removes repeated headers/footers, drops pages with no text."""
    split = [(n, [ln.strip() for ln in text.splitlines()]) for n, text in pages]

    repeated: set[str] = set()
    if len(split) >= 4:
        counts = Counter(ln for _, lines in split for ln in set(lines) if ln and len(ln) <= 80)
        threshold = max(3, int(0.6 * len(split)))
        repeated = {ln for ln, count in counts.items() if count >= threshold}

    cleaned = []
    for number, lines in split:
        text = clean_text("\n".join(ln for ln in lines if ln not in repeated))
        if text:
            cleaned.append((number, text))
    return cleaned