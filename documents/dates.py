"""Finding and reading dates in document text.

Dates are read DAY FIRST (DD/MM/YYYY), the usual order in Pakistan. A date that could
also be read month-first (for example 03/04/2025) is marked ambiguous so a person checks it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

SOON_DAYS = 30
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
          r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")

_YMD = re.compile(r"(?<![\d/.\-])(\d{4})\s?[/\-.]\s?(\d{1,2})\s?[/\-.]\s?(\d{1,2})(?![\d/])")
_DMY = re.compile(r"(?<![\d/.\-])(\d{1,2})\s?[/\-.]\s?(\d{1,2})\s?[/\-.]\s?(\d{4})(?![\d/])")
_DMONY = re.compile(r"(?<!\w)(\d{1,2})(?:st|nd|rd|th)?[\s\-]*" + _MONTH + r"\b\.?,?[\s\-]*(\d{4})(?!\d)", re.I)
_MONDY = re.compile(r"\b" + _MONTH + r"\b\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)", re.I)

_EXPIRY_WORDS = ("date of expiry", "expiry date", "expires on", "expires", "expiry", "expiration",
                 "valid until", "valid upto", "valid up to", "valid till", "valid to", "valid through")
_ISSUE_WORDS = ("date of issue", "issue date", "issued on", "issued", "valid from",
                "date of registration", "registered on", "effective from")
_RANGE_END = re.compile(r"\b(?:to|until|till|upto)\s*[:\-]?$")


@dataclass(frozen=True)
class DateHit:
    value: date
    raw: str
    start: int
    ambiguous: bool = False


def _make(year: int, month: int, day: int) -> Optional[date]:
    if not 1950 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(text: str) -> list[DateHit]:
    hits: list[DateHit] = []
    for m in _YMD.finditer(text):
        d = _make(int(m[1]), int(m[2]), int(m[3]))
        if d:
            hits.append(DateHit(d, m.group(0), m.start()))
    for m in _DMY.finditer(text):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if a > 12:
            d, amb = _make(y, b, a), False       # must be day-first
        elif b > 12:
            d, amb = _make(y, a, b), False       # must be month-first
        else:
            d, amb = _make(y, b, a), a != b      # day-first assumed; ambiguous if the two differ
        if d:
            hits.append(DateHit(d, m.group(0), m.start(), amb))
    for m in _DMONY.finditer(text):
        d = _make(int(m[3]), MONTHS[m[2][:3].lower()], int(m[1]))
        if d:
            hits.append(DateHit(d, m.group(0), m.start()))
    for m in _MONDY.finditer(text):
        d = _make(int(m[3]), MONTHS[m[1][:3].lower()], int(m[2]))
        if d:
            hits.append(DateHit(d, m.group(0), m.start()))

    hits.sort(key=lambda h: h.start)
    kept: list[DateHit] = []
    last_end = -1
    for h in hits:
        if h.start >= last_end:
            kept.append(h)
            last_end = h.start + len(h.raw)
    return kept


def parse_date_value(value: str) -> Optional[DateHit]:
    found = find_dates(value or "")
    return found[0] if found else None


def rule_dates(text: str) -> dict:
    """Assigns dates to 'issue_date' / 'expiry_date' from the words just before them."""
    found: dict = {}
    for hit in find_dates(text):
        before = text[max(0, hit.start - 45): hit.start].lower()
        exp = max((before.rfind(w) for w in _EXPIRY_WORDS), default=-1)
        iss = max((before.rfind(w) for w in _ISSUE_WORDS), default=-1)
        key = None
        if exp >= 0 and exp >= iss:
            key = "expiry_date"
        elif iss >= 0 and _RANGE_END.search(before.rstrip()):
            key = "expiry_date"          # "valid from 01/01/2024 to 31/12/2025"
        elif iss >= 0:
            key = "issue_date"
        if key:
            found.setdefault(key, hit)
    return found


def expiry_state(expiry: date, today: date) -> str:
    if expiry < today:
        return "expired"
    if expiry <= today + timedelta(days=SOON_DAYS):
        return "soon"
    return "ok"


def fmt(d: date) -> str:
    return d.strftime("%d %b %Y")