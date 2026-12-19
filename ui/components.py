"""Reusable UI components for RegulaFlow AI."""
from __future__ import annotations

import re
from contextlib import contextmanager
from html import escape
from typing import Iterator, Optional, Sequence

import streamlit as st

from ui.icons import icon


class RawHTML(str):
    """A string that is already safe HTML (will not be escaped again)."""


def render_html(markup: str) -> None:
    # Collapse whitespace: Markdown treats 4-space indented lines as code blocks.
    st.markdown(" ".join(markup.split()), unsafe_allow_html=True)


def _demo_tag() -> str:
    return '<span class="rf-demo-tag">Demo</span>'


# ---------------- badges
_BADGE_TONES = {"success", "info", "warning", "danger", "neutral"}

STATUS_TONES = {
    "done": "success",
    "completed": "success",
    "configured": "success",
    "in progress": "info",
    "needs verification": "warning",
    "medium": "warning",
    "high": "danger",
    "not started": "neutral",
    "low": "neutral",
    "not configured": "neutral",
}


def status_badge(label: str, tone: Optional[str] = None) -> RawHTML:
    tone = tone or STATUS_TONES.get(label.lower(), "neutral")
    if tone not in _BADGE_TONES:
        tone = "neutral"
    return RawHTML(f'<span class="rf-badge rf-badge-{tone}">{escape(label)}</span>')


# ---------------- layout
def page_header(
    title: str,
    subtitle: Optional[str] = None,
    eyebrow: Optional[str] = None,
    badge: Optional[RawHTML] = None,
) -> None:
    eyebrow_html = f'<div class="rf-eyebrow">{escape(eyebrow)}</div>' if eyebrow else ""
    subtitle_html = f'<div class="rf-page-subtitle">{escape(subtitle)}</div>' if subtitle else ""
    badge_html = badge or ""
    render_html(
        f"""
        <div class="rf-page-header">
          <div>{eyebrow_html}<div class="rf-page-title">{escape(title)}</div>{subtitle_html}</div>
          <div>{badge_html}</div>
        </div>
        """
    )


def section_title(title: str, subtitle: Optional[str] = None, demo: bool = False) -> None:
    sub = f'<div class="rf-section-sub">{escape(subtitle)}</div>' if subtitle else ""
    tag = _demo_tag() if demo else ""
    render_html(
        f"""
        <div class="rf-section-title">
          <div class="rf-section-title-row">
            <span class="rf-section-title-text">{escape(title)}</span>{tag}
          </div>{sub}
        </div>
        """
    )


def hero_banner(eyebrow: str, title: str, text: str) -> None:
    render_html(
        f"""
        <div class="rf-hero">
          <div class="rf-eyebrow">{escape(eyebrow)}</div>
          <div class="rf-hero-title">{escape(title)}</div>
          <div class="rf-hero-text">{escape(text)}</div>
        </div>
        """
    )


def demo_banner(
    message: str = (
        "Demo data: the values on this page are placeholders for layout preview only. "
        "They are not real compliance results or regulatory information."
    ),
) -> None:
    render_html(f'<div class="rf-banner">{icon("alert-triangle", 18)}<div>{escape(message)}</div></div>')


# ---------------- cards
def metric_card(
    label: str,
    value: str,
    helper: Optional[str] = None,
    icon_name: str = "shield-check",
    tone: str = "teal",
    demo: bool = False,
) -> None:
    """tone: teal | amber | green | neutral"""
    if tone not in {"teal", "amber", "green", "neutral"}:
        tone = "teal"
    help_html = f'<span class="rf-metric-help">{escape(helper)}</span>' if helper else ""
    tag = _demo_tag() if demo else ""
    foot = f'<div class="rf-metric-foot">{help_html}{tag}</div>' if (help_html or tag) else ""
    render_html(
        f"""
        <div class="rf-metric rf-tone-{tone}">
          <div class="rf-metric-top">
            <div class="rf-metric-label">{escape(label)}</div>
            <div class="rf-metric-icon">{icon(icon_name, 20)}</div>
          </div>
          <div class="rf-metric-value">{escape(value)}</div>{foot}
        </div>
        """
    )

def feature_card(icon_name: str, title: str, text: str, tone: str = "teal") -> None:
    """tone: teal | amber | green (sets the top accent bar and icon colour)"""
    if tone not in {"teal", "amber", "green"}:
        tone = "teal"
    render_html(
        f"""
        <div class="rf-card rf-feature rf-tone-{tone}">
          <div class="rf-feature-icon">{icon(icon_name, 20)}</div>
          <div class="rf-feature-title">{escape(title)}</div>
          <div class="rf-feature-text">{escape(text)}</div>
        </div>
        """
    )


@contextmanager
def form_section(title: str, description: Optional[str] = None, demo: bool = False) -> Iterator[None]:
    """Titled card wrapping form fields. Title must be unique per page."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    desc = f'<div class="rf-form-desc">{escape(description)}</div>' if description else ""
    tag = _demo_tag() if demo else ""
    with st.container(key=f"rfsection-{slug}"):
        render_html(f'<div class="rf-form-title">{escape(title)} {tag}</div>{desc}')
        yield


# ---------------- data display
def simple_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
    def cell(value: object) -> str:
        return value if isinstance(value, RawHTML) else escape(str(value))

    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in row) + "</tr>" for row in rows)
    render_html(
        f'<div class="rf-table-wrap"><table class="rf-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def progress_bar(label: str, value: int, tone: str = "teal") -> None:
    pct = max(0, min(100, int(value)))
    fill = {"amber": " rf-fill-amber", "green": " rf-fill-green"}.get(tone, "")
    render_html(
        f"""
        <div class="rf-progress">
          <div class="rf-progress-head"><span>{escape(label)}</span><span>{pct}%</span></div>
          <div class="rf-progress-track"><div class="rf-progress-fill{fill}" style="width:{pct}%"></div></div>
        </div>
        """
    )


def checklist(items: Sequence[tuple[str, bool]]) -> None:
    rows = "".join(
        f'<div class="rf-checklist-item{" rf-done" if done else ""}">'
        f'<span class="rf-check">{icon("check-circle", 14) if done else ""}</span>'
        f'<span class="rf-checklist-label">{escape(label)}</span></div>'
        for label, done in items
    )
    render_html(f'<div class="rf-card">{rows}</div>')


# ---------------- states
def empty_state(title: str, message: str, icon_name: str = "inbox") -> None:
    render_html(
        f"""
        <div class="rf-empty">
          <div class="rf-empty-icon">{icon(icon_name, 26)}</div>
          <div class="rf-empty-title">{escape(title)}</div>
          <div class="rf-empty-text">{escape(message)}</div>
        </div>
        """
    )


@contextmanager
def loading_state(message: str = "Loading...") -> Iterator[None]:
    with st.spinner(message):
        yield


def skeleton_cards(count: int = 3, lines: int = 3) -> None:
    widths = ["60%", "90%", "75%", "85%"]
    line_html = "".join(
        f'<div class="rf-skeleton-line" style="width:{widths[i % len(widths)]}"></div>'
        for i in range(lines)
    )
    cards = "".join(f'<div class="rf-skeleton-card">{line_html}</div>' for _ in range(count))
    render_html(f'<div class="rf-skeleton-row">{cards}</div>')


# ---------------- buttons
def primary_button(label, key=None, icon_name=None, disabled=False, on_click=None, args=None) -> bool:
    """Teal call-to-action. icon_name example: ':material/save:'"""
    return st.button(label, key=key, type="primary", icon=icon_name,
                     disabled=disabled, on_click=on_click, args=args)


def secondary_button(label, key=None, icon_name=None, disabled=False, on_click=None, args=None) -> bool:
    return st.button(label, key=key, type="secondary", icon=icon_name,
                     disabled=disabled, on_click=on_click, args=args)

# ---------------- wizard progress
def step_indicator(steps: Sequence[str], current: int) -> None:
    """Horizontal progress indicator. `current` is zero-based."""
    parts = []
    for i, label in enumerate(steps):
        state = "done" if i < current else "active" if i == current else "todo"
        dot = icon("check-circle", 16) if state == "done" else str(i + 1)
        parts.append(
            f'<div class="rf-step rf-step-{state}"><span class="rf-step-dot">{dot}</span>'
            f'<span class="rf-step-label">{escape(label)}</span></div>'
        )
        if i < len(steps) - 1:
            line = " rf-line-done" if i < current else ""
            parts.append(f'<div class="rf-step-line{line}"></div>')
    render_html(
        f'<div class="rf-steps-meta">Step {current + 1} of {len(steps)}</div>'
        f'<div class="rf-steps">{"".join(parts)}</div>'
    )