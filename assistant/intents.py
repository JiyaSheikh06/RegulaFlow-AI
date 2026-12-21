"""Simple, readable rules that decide what kind of question was asked, and match a question
to the requirements in the user's assessment. No AI is used here."""
from __future__ import annotations

import re

from agents.schemas import STATUS_ORDER

STOPWORDS = frozenset(
    "a an and are as at be by can could do does for from has have how i if in is it its may me my of on or our "
    "should so than that the their them then there these this those to was we what when where which who why will "
    "with would you your need needs needed require required requires requirement requirements apply applies "
    "applicable business businesses food about explain tell give show please".split()
)

_GREETING = re.compile(
    r"^(?:hi|hello|hey|salam|assalam[\w\- ]{0,20}|good (?:morning|afternoon|evening)|thanks|thank you|help|"
    r"what can you (?:do|help me with))\s*[!.?]*$", re.I)
_VERDICT = re.compile(
    r"\b(?:am i|are we|is (?:my|our) (?:business|restaurant|cafe|bakery|kitchen|outlet)|will i|would i)\b.{0,40}"
    r"\b(?:compliant|compliance|legal|illegal|approved|certified|fined|penali[sz]ed|shut down)\b"
    r"|\b(?:certify|guarantee)\b.{0,30}\b(?:compliant|compliance|legal|valid|genuine|authentic)\b"
    r"|\bis (?:my|this|the) (?:licen[cs]e|certificate|document|registration)\b.{0,20}"
    r"\b(?:valid|genuine|real|authentic|fake|approved)\b", re.I)
_WHY = re.compile(r"\bwhy\b.{0,60}\b(?:appl(?:y|ies|icable)|need(?:ed)?|required|relevant|have to|must)\b", re.I)
_TASKS = re.compile(
    r"\btasks?\b|\baction plan\b|\bto-?do\b|\bpending\b|\boutstanding\b|\bremaining\b|what'?s left|what is left"
    r"|\bnext steps?\b|\bwhat (?:should|do) i (?:complete|work on|tackle|start with)\b"
    r"|\bwhat (?:should|do) i do (?:next|first)\b|\bwhere (?:should|do) i start\b"
    r"|\b(?:my|upcoming) deadlines?\b|\bhow (?:many|much) .{0,30}(?:done|completed|finished)\b|\bmy progress\b", re.I)
_LAW_WORDS = re.compile(r"\b(?:require[sd]?|law|laws|regulation|regulations|act|rules?|authority)\b", re.I)
_DOCS = re.compile(
    r"\b(?:my|our|uploaded)\b.{0,25}\b(?:documents?|files?|certificates?|licen[cs]es?)\b|\b(?:have|did) i uploaded\b"
    r"|\bexpir(?:ed|ing|y)\b.{0,25}\bdocuments?\b"
    r"|\bdocuments?\b.{0,25}\b(?:expired|expiring|flagged|need(?:s)? (?:attention|review))\b", re.I)


def classify(question: str) -> str:
    """greeting | verdict | why | tasks | documents_status | regulatory"""
    q = " ".join((question or "").replace("\u2019", "'").split())
    if _GREETING.match(q):
        return "greeting"
    if _VERDICT.search(q):
        return "verdict"
    if _WHY.search(q):
        return "why"
    if _TASKS.search(q) and not (_LAW_WORDS.search(q) and not re.search(r"\bmy\b", q, re.I)):
        return "tasks"
    if _DOCS.search(q) and not re.search(r"\brequire[sd]?\b", q, re.I):
        return "documents_status"
    return "regulatory"


def task_filter(question: str) -> str:
    """deadlines | review | in_progress | pending | next | progress | overview"""
    q = (question or "").lower()
    if re.search(r"\bdeadlines?\b|\bdue\b|\bupcoming\b", q):
        return "deadlines"
    if "under review" in q:
        return "review"
    if "in progress" in q:
        return "in_progress"
    if re.search(r"\bpending\b|\boutstanding\b|\bremaining\b|\bleft\b|\bto-?do\b|\bnot started\b", q):
        return "pending"
    if re.search(r"\bnext\b|\bfirst\b|\bstart\b|\bpriority\b|\bshould\b|\bwork on\b", q):
        return "next"
    if re.search(r"\bcomplete[d]?\b|\bdone\b|\bfinished\b|\bprogress\b|\bhow (?:many|much)\b", q):
        return "progress"
    return "overview"


# ------------------------------------------------------------ matching words
def norm(text: str) -> str:
    text = (text or "").lower().replace("licence", "license")
    return re.sub(r"[^a-z0-9\s]", " ", text)


def _stem(word: str) -> str:
    for suffix in ("ing", "es", "s", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> set:
    return {_stem(w) for w in norm(text).split() if len(w) >= 3 and w not in STOPWORDS}


def match_requirements(question: str, requirements: list, limit: int = 3) -> list:
    """Returns [(score, requirement)] for requirements whose name or topic shares words with the question."""
    wanted = tokens(question)
    rank = {s: i for i, s in enumerate(STATUS_ORDER)}
    scored = []
    for r in requirements:
        score = len(wanted & (tokens(r["requirement_name"]) | tokens(r.get("area", ""))))
        if score:
            scored.append((score, r))
    scored.sort(key=lambda item: (-item[0], rank.get(item[1]["applicability"], 99), item[1]["requirement_name"].casefold()))
    return scored[:limit]