"""Which cities have VERIFIED regulatory coverage.

Phase 3 will replace VERIFIED_COVERAGE_CITIES with a lookup of verified
regulatory sources. Until then it is empty, so the app never claims coverage.
"""
from __future__ import annotations

from core.constants import SUPPORTED_CITIES

VERIFIED_COVERAGE_CITIES: frozenset[str] = frozenset()


def _canonical(city: str) -> str:
    name = " ".join(city.split())
    for supported in SUPPORTED_CITIES:
        if supported.casefold() == name.casefold():
            return supported
    return name


def coverage_status(city: str) -> str:
    """Returns 'verified', 'pending' or 'unsupported'."""
    name = _canonical(city)
    if name in VERIFIED_COVERAGE_CITIES:
        return "verified"
    if name in SUPPORTED_CITIES:
        return "pending"
    return "unsupported"


def coverage_message(city: str) -> str:
    name = _canonical(city)
    status = coverage_status(name)
    if status == "verified":
        return f"Verified regulatory coverage is available for {name}."
    if status == "pending":
        return (
            f"{name} is one of our planned cities, but verified regulatory sources for it have "
            "not been added yet. Until they are, requirements for this city will be marked "
            "Needs Verification."
        )
    return (
        f"Verified regulatory coverage for {name} is not available yet. You can still save "
        "your profile, but we won't show requirements for this city until verified coverage "
        "is added."
    )


def coverage_badge(status: str) -> tuple[str, str]:
    """(label, tone) for status_badge()."""
    return {
        "verified": ("Verified coverage", "success"),
        "pending": ("Coverage being verified", "warning"),
    }.get(status, ("Not covered yet", "neutral"))