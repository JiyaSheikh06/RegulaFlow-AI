"""Answers built directly from the user's own records. No AI and no guessing, so they cannot invent anything."""
from __future__ import annotations

from agents.schemas import STATUS_CONDITIONAL, STATUS_MANDATORY, STATUS_VERIFY
from assistant.intents import match_requirements, task_filter
from assistant.models import Context, Reply
from core.constants import BUSINESS_CATEGORIES, OPERATING_STATUSES, SERVICE_MODES
from documents.dates import fmt
from documents.types import type_label
from planning.builder import clean_text
from planning.rules import PRIORITIES, PRIORITY_RANK, STATUSES

DOC_STATUS_TEXT = {
    "reviewed": "No issues flagged", "needs_review": "Needs manual review", "possibly_expired": "Possibly expired",
    "unreadable": "Could not read", "failed": "Review failed", "not_reviewed": "Not reviewed",
}
DOC_ATTENTION = ("needs_review", "unreadable", "failed", "possibly_expired")
CATEGORY_WORDS = {"restaurant": "restaurant", "cafe": "cafe", "bakery": "bakery", "catering": "catering business"}


def _n(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def _relabel(sources: list, limit: int = 3) -> list:
    """Numbers sources S1, S2... for this reply and removes repeats."""
    out, seen = [], set()
    for s in sources:
        key = (s.get("title"), s.get("page"))
        if key in seen:
            continue
        seen.add(key)
        out.append({**s, "label": f"S{len(out) + 1}"})
        if len(out) >= limit:
            break
    return out


def _cited(tasks: list) -> list:
    return [s for t in tasks for s in t.get("sources", []) if s.get("cited")]


def _open_key(t: dict):
    return (PRIORITY_RANK[t["priority"]], 0 if t["status"] == "in_progress" else 1, t["title"].casefold())


def _lines(items: list, limit: int = 8) -> str:
    rows = [f"- **{t['title']}**: {PRIORITIES[t['priority']]} priority, {STATUSES[t['status']]}" for t in items[:limit]]
    if len(items) > limit:
        rows.append(f"- and {len(items) - limit} more")
    return "\n".join(rows)


def suggested_questions(ctx: Context) -> list:
    word = "food business"
    if ctx.business:
        word = CATEGORY_WORDS.get(ctx.business.get("business_type"), "food business")
    questions = [f"What licences may my {word} require?", "Which documents are required for food business licensing?"]
    if ctx.requirements:
        questions.append("Why does this requirement apply to my business?")
    if ctx.tasks:
        questions += ["What should I complete next?", "Which of my compliance tasks are still pending?"]
    if not ctx.requirements and not ctx.tasks:
        questions.append("What can you help me with?")
    return questions


def needs_profile() -> Reply:
    return Reply("I need your business profile to answer that. Please complete it first, it takes about two minutes.",
                 "needs_info", actions=[("Go to Business Profile", "business_profile")])


def greeting_reply(ctx: Context) -> Reply:
    text = ("Hello! I can help you understand which food regulations may apply to your business in Punjab.\n\n"
            "- I answer regulatory questions **from official sources**, and show you which ones.\n"
            "- I can tell you which of **your tasks** are pending, what to do next, and which documents need attention.\n"
            "- I can explain **why a requirement** in your assessment may apply to you.\n\n"
            "I give guidance only. I cannot confirm that your business is compliant. When I am not sure, I will say "
            "Needs Verification.")
    return Reply(text, "greeting", follow_ups=suggested_questions(ctx)[:4])


def verdict_reply(ctx: Context) -> Reply:
    text = ("I can't tell you whether your business is compliant, approved or legally valid, and no AI tool can. "
            "Only the relevant authority can confirm that.\n\nWhat I can do is show which requirements may apply to you, "
            "what is still open in your action plan, and the official sources behind each point.")
    return Reply(text, "declined", follow_ups=["Which of my compliance tasks are still pending?",
                                               "What licences may my food business require?"],
                 actions=[("Open Compliance Assessment", "compliance_assessment"), ("Open Action Plan", "action_plan")])


# ------------------------------------------------------------ tasks
def _summary_line(count: dict) -> str:
    return (f"{count['pending']} pending, {count['in_progress']} in progress, "
            f"{count['under_review']} under review, {count['completed']} completed.")


def _deadline_reply(open_tasks: list) -> Reply:
    dated = sorted((t for t in open_tasks if t.get("due_date")), key=lambda t: t["due_date"])
    reminders = sorted((t for t in open_tasks if t.get("reminder_date")), key=lambda t: t["reminder_date"])
    if dated:
        rows = [f"- **{t['title']}**: official due date {fmt(t['due_date'])}"
                + (f". {t['due_date_evidence']}" if t.get("due_date_evidence") else "") for t in dated[:6]]
        text = "These tasks have an **official due date** stated in a source:\n\n" + "\n".join(rows) \
               + "\n\nPlease confirm each date on the official source."
    else:
        text = ("None of your open tasks has an official due date. Our verified sources do not state one for them, "
                "so please check deadlines with the relevant authority.")
    if reminders:
        text += "\n\n**Your own reminders** (not official deadlines):\n" + "\n".join(
            f"- {t['title']}: {fmt(t['reminder_date'])}" for t in reminders[:6])
    return Reply(text, "from_records", sources=_relabel(_cited(dated)), actions=[("Open Action Plan", "action_plan")])


def task_reply(ctx: Context, question: str) -> Reply:
    if ctx.business is None:
        return needs_profile()
    tasks = ctx.tasks
    if not tasks:
        if ctx.assessment is None:
            return Reply("You do not have an action plan yet. It is built from your Compliance Assessment, so please "
                         "run that first.", "needs_info", actions=[("Go to Compliance Assessment", "compliance_assessment")])
        return Reply("You have not generated your action plan yet. It turns your assessment into tasks you can track.",
                     "needs_info", actions=[("Open Action Plan", "action_plan")])

    total = len(tasks)
    count = {key: sum(1 for t in tasks if t["status"] == key) for key in STATUSES}
    open_tasks = sorted((t for t in tasks if t["status"] != "completed"), key=_open_key)
    mode = task_filter(question)
    if mode == "deadlines":
        return _deadline_reply(open_tasks)

    shown: list = []
    if mode in ("pending", "in_progress", "review"):
        key = {"pending": "pending", "in_progress": "in_progress", "review": "under_review"}[mode]
        label = STATUSES[key].lower()
        shown = sorted((t for t in tasks if t["status"] == key), key=_open_key)
        if shown:
            text = f"You have **{_n(len(shown), label + ' task')}** (out of {total} in your plan):\n\n{_lines(shown)}"
        else:
            text = f"You have no tasks marked {label}. {_summary_line(count)}"
    elif mode == "progress":
        done = count["completed"]
        text = f"**{done} of {total} tasks are completed** ({round(100 * done / total)}%). {_summary_line(count)}"
        high_open = sum(1 for t in open_tasks if t["priority"] == "high")
        if high_open:
            text += f"\n\n{_n(high_open, 'high-priority task')} still open."
        shown = open_tasks[:3]
    else:
        if not open_tasks:
            text = f"Every one of your {total} tasks is completed. Run the assessment again whenever your business changes."
        else:
            shown = open_tasks[:3]
            rows = []
            for i, t in enumerate(shown, start=1):
                extra = " You have already started it." if t["status"] == "in_progress" else ""
                rows.append(f"{i}. **{t['title']}**: {PRIORITIES[t['priority']]} priority. {t['priority_reason']}{extra}")
            text = "Based on your action plan, I would focus on these first:\n\n" + "\n".join(rows)

    text += ("\n\nThis comes from your saved action plan, so the statuses are exactly what you set. "
             "Open the Action Plan to update them.")
    focus = shown[0]["related_requirement"] if shown and shown[0].get("kind") == "requirement" else ""
    return Reply(text, "from_records", sources=_relabel(_cited(shown[:3])), actions=[("Open Action Plan", "action_plan")],
                 follow_ups=["Why does this requirement apply to my business?"] if focus else [], focus=focus)


# ------------------------------------------------------------ why a requirement applies
def profile_line(business: dict) -> str:
    details = business.get("details") or {}
    modes = ", ".join(SERVICE_MODES.get(m, m) for m in details.get("service_modes", [])) or "not provided"
    packaged = {True: "sells packaged food", False: "does not sell packaged food"}.get(details.get("sells_packaged_food"), "packaged food not stated")
    return (f"{BUSINESS_CATEGORIES.get(business.get('business_type'), 'food business')} in {business.get('city', 'Punjab')}, "
            f"{business.get('staff_count', 0)} employee(s), {OPERATING_STATUSES.get(business.get('operating_status'), 'status not stated').lower()}, "
            f"serves via {modes}, {packaged}")


def why_reply(ctx: Context, question: str, focus: str) -> Reply:
    if ctx.business is None:
        return needs_profile()
    reqs = ctx.requirements
    if not reqs:
        return Reply("To explain why a requirement may apply, I need the results of your Compliance Assessment. "
                     "Please run it first.", "needs_info", actions=[("Go to Compliance Assessment", "compliance_assessment")])

    scored = match_requirements(question, reqs, limit=3)
    target = None
    if scored and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        target = scored[0][1]
    elif focus:
        target = next((r for r in reqs if r["requirement_name"] == focus), None)
    if target is None:
        candidates = [r for _, r in scored] or [r for r in reqs if r["applicability"] in (STATUS_MANDATORY, STATUS_CONDITIONAL)]
        candidates = (candidates or reqs)[:5]
        names = "\n".join(f"- {r['requirement_name']}" for r in candidates)
        return Reply("Which requirement do you mean? Ask again with its name, for example:\n\n" + names, "needs_info",
                     follow_ups=[f"Why does {r['requirement_name']} apply to my business?" for r in candidates[:3]])

    status = target["applicability"]
    lines = [f"**{target['requirement_name']}** is classified as **{status}** for your business in your latest assessment."]
    if target.get("legal_nature") and target["legal_nature"] != "Unclear":
        lines.append(f"Type: {target['legal_nature'].lower()}.")
    lines.append("**Why it may apply:** " + clean_text(target["explanation"]))
    lines.append("**Your business details used:** " + profile_line(ctx.business) + ".")
    if target.get("conditions"):
        lines.append("**Conditions:** " + "; ".join(target["conditions"]) + ".")
    lines.append("**Documents named in the source:** " + (", ".join(target["required_documents"])
                                                          if target.get("required_documents") else "None stated in the retrieved sources."))
    related = [t for t in ctx.tasks if t["related_requirement"] == target["requirement_name"]]
    if related:
        lines.append(f"**Related task in your action plan:** {related[0]['title']} ({STATUSES[related[0]['status']]}).")
    if target.get("needs_review"):
        lines.append("**Flagged for human review:** " + (target.get("review_reason") or "please confirm this with the authority."))
    lines.append("This is automatic guidance based on official sources. Only the relevant authority can confirm what applies to you.")

    sources = [s for s in target.get("sources", []) if s.get("cited")] or target.get("sources", [])
    return Reply("\n\n".join(lines), "needs_verification" if status == STATUS_VERIFY else "from_records",
                 sources=_relabel(sources, 3), actions=[("Open Compliance Assessment", "compliance_assessment")],
                 follow_ups=["What should I complete next?"] if ctx.tasks else [], focus=target["requirement_name"])


# ------------------------------------------------------------ documents
def documents_reply(ctx: Context) -> Reply:
    if ctx.business is None:
        return needs_profile()
    docs = ctx.documents
    if not docs:
        return Reply("You have not uploaded any documents. Uploading is optional. If you do upload some, I can tell you "
                     "which ones need attention.", "from_records", actions=[("Open My Documents", "my_documents")])
    attention = [d for d in docs if d["review_status"] in DOC_ATTENTION]
    ordered = attention + [d for d in docs if d not in attention]
    rows = []
    for d in ordered:
        line = f"- **{d['filename']}** ({type_label(d['document_type'])}): {DOC_STATUS_TEXT.get(d['review_status'], 'Not reviewed')}"
        if d.get("expiry_date"):
            line += f", expiry date read from the document: {fmt(d['expiry_date'])}"
        rows.append(line)
    text = (f"You have uploaded **{_n(len(docs), 'document')}**, and **{len(attention)}** need attention:\n\n" + "\n".join(rows)
            + "\n\nThese are automatic checks only. They do not confirm that a document is genuine, approved or legally valid.")
    return Reply(text, "from_records", actions=[("Open My Documents", "my_documents")])