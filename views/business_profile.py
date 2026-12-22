"""Business Profile: multi-step onboarding wizard and profile summary."""
from __future__ import annotations

import logging

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from core.auth import current_user_id
from core.business_service import load_business, save_business
from core.business_validators import validate_all, validate_step
from core.constants import (
    BUSINESS_CATEGORIES,
    BUSINESS_STRUCTURES,
    OPERATING_STATUSES,
    OTHER_CITY,
    SERVICE_MODES,
    SUPPORTED_CITIES,
    SUPPORTED_PROVINCE,
)
from core.coverage import coverage_badge, coverage_message, coverage_status
from core.database import DatabaseNotConfigured
from ui.components import (
    form_section,
    loading_state,
    page_header,
    primary_button,
    secondary_button,
    section_title,
    simple_table,
    status_badge,
    step_indicator,
)

logger = logging.getLogger(__name__)

STEP_TITLES = ["Basics", "Location", "Operations", "Review"]
DRAFT_KEY, STEP_KEY, MODE_KEY, FLASH_KEY = "ob_draft", "ob_step", "ob_mode", "ob_flash"

DB_UNAVAILABLE = "We couldn't reach the database. Please try again in a moment."
DB_NOT_CONFIGURED = "The database is not configured. Add DATABASE_URL to your .env file and restart the app."


# ------------------------------------------------------------ small helpers
def _index(options: list, value):
    return options.index(value) if value in options else None


def _empty_draft() -> dict:
    return {
        "name": "", "category": None, "structure": None,
        "province": SUPPORTED_PROVINCE, "city_choice": None, "other_city": "", "address": "",
        "employee_count": 0, "operating_status": None, "service_modes": [],
        "sells_packaged_food": None, "existing_licences": "",
    }


def _draft_from_business(b: dict) -> dict:
    d = _empty_draft()
    details = b.get("details") or {}
    d.update(
        name=b["name"], category=b["business_type"], structure=b["business_structure"],
        address=b.get("address", ""), employee_count=b["staff_count"],
        operating_status=b["operating_status"],
        service_modes=list(details.get("service_modes", [])),
        sells_packaged_food=details.get("sells_packaged_food"),
        existing_licences=details.get("existing_licences", ""),
    )
    if b["city"] in SUPPORTED_CITIES:
        d["city_choice"] = b["city"]
    else:
        d["city_choice"], d["other_city"] = OTHER_CITY, b["city"]
    return d


def _show_errors(slot, messages: list[str]) -> None:
    with slot:
        if len(messages) == 1:
            st.error(messages[0])
        else:
            st.error("\n".join(f"- {m}" for m in messages))


def _coverage_notice(city: str) -> None:
    status = coverage_status(city)
    message = coverage_message(city)
    if status == "verified":
        st.success(message)
    elif status in ("pending", "province"):
        st.info(message)
    else:
        st.warning(message)


def _summary_rows(f: dict) -> list:
    details = f.get("details") or {}
    modes = ", ".join(SERVICE_MODES.get(m, m) for m in details.get("service_modes", [])) or "Not provided"
    packaged = {True: "Yes", False: "No"}.get(details.get("sells_packaged_food"), "Not provided")
    label, tone = coverage_badge(coverage_status(f["city"]))
    return [
        ("Business name", f["name"]),
        ("Category", BUSINESS_CATEGORIES.get(f["business_type"], f["business_type"])),
        ("Business structure", BUSINESS_STRUCTURES.get(f["business_structure"], f["business_structure"])),
        ("Province", f["province"]),
        ("City", f["city"]),
        ("Regulatory coverage", status_badge(label, tone)),
        ("Address", f.get("address") or "Not provided"),
        ("Employees", str(f["staff_count"])),
        ("Operating status", OPERATING_STATUSES.get(f["operating_status"], f["operating_status"])),
        ("How you serve customers", modes),
        ("Sells packaged food", packaged),
        ("Licences you already hold (your words)", details.get("existing_licences") or "None entered"),
    ]


# ------------------------------------------------------------ state callbacks
def _start_edit(business: dict) -> None:
    st.session_state[DRAFT_KEY] = _draft_from_business(business)
    st.session_state[STEP_KEY] = 0
    st.session_state[MODE_KEY] = "wizard"


def _leave_wizard() -> None:
    for key in (DRAFT_KEY, STEP_KEY, MODE_KEY):
        st.session_state.pop(key, None)


# ------------------------------------------------------------ wizard steps
def _step_basics(d: dict) -> dict:
    with form_section("Business basics", "The essentials: what your business is called and what it does."):
        name = st.text_input("Business name", value=d["name"], max_chars=150, key="ob_name")
        categories = list(BUSINESS_CATEGORIES)
        category = st.selectbox(
            "Business category", categories, index=_index(categories, d["category"]),
            format_func=BUSINESS_CATEGORIES.get, placeholder="Choose a category", key="ob_category",
            help="Choose the option that best matches how your business works.",
        )
        structures = list(BUSINESS_STRUCTURES)
        structure = st.selectbox(
            "Business structure", structures, index=_index(structures, d["structure"]),
            format_func=BUSINESS_STRUCTURES.get, placeholder="Choose a structure", key="ob_structure",
        )
    return {"name": name, "category": category, "structure": structure}


def _step_location(d: dict) -> dict:
    with form_section("Where is your business?", "RegulaFlow AI currently supports food businesses in Punjab only."):
        province = st.selectbox("Province", [SUPPORTED_PROVINCE], index=0, disabled=True, key="ob_province")
        city_options = list(SUPPORTED_CITIES) + [OTHER_CITY]
        city_choice = st.selectbox(
            "City", city_options, index=_index(city_options, d["city_choice"]),
            format_func=lambda c: "Another city in Punjab" if c == OTHER_CITY else c,
            placeholder="Choose your city", key="ob_city",
        )
        other_city = d["other_city"]
        if city_choice == OTHER_CITY:
            other_city = st.text_input("Your city", value=d["other_city"], max_chars=80, key="ob_other_city")

        if city_choice in SUPPORTED_CITIES:
            _coverage_notice(city_choice)
        elif city_choice == OTHER_CITY and other_city.strip():
            _coverage_notice(other_city)

        address = st.text_area(
            "Business address or location", value=d["address"], max_chars=300, key="ob_address",
            help="Street, market or area, and a nearby landmark if helpful.",
        )
    return {"province": province, "city_choice": city_choice, "other_city": other_city, "address": address}


def _step_operations(d: dict) -> dict:
    with form_section("How do you operate?", "These answers help us understand your business. They are self-reported."):
        employee_count = st.number_input(
            "Number of employees", min_value=0, max_value=10000, step=1,
            value=int(d["employee_count"]), key="ob_employees",
            help="Include yourself and any family members who work in the business.",
        )
        statuses = list(OPERATING_STATUSES)
        operating_status = st.radio(
            "Operating status", statuses, index=_index(statuses, d["operating_status"]),
            format_func=OPERATING_STATUSES.get, horizontal=True, key="ob_status",
        )
        service_modes = st.multiselect(
            "How do you serve customers?", list(SERVICE_MODES),
            default=[m for m in d["service_modes"] if m in SERVICE_MODES],
            format_func=SERVICE_MODES.get, placeholder="Select all that apply", key="ob_modes",
        )
        sells_packaged_food = st.radio(
            "Do you sell packaged food under your own name or label?", [True, False],
            index=_index([True, False], d["sells_packaged_food"]),
            format_func=lambda v: "Yes" if v else "No", horizontal=True, key="ob_packaged",
        )
        existing_licences = st.text_area(
            "Licences or registrations you already hold (optional)", value=d["existing_licences"],
            max_chars=500, key="ob_licences",
            help="Write them in your own words. We don't check or verify them in this step.",
        )
    return {
        "employee_count": int(employee_count), "operating_status": operating_status,
        "service_modes": service_modes, "sells_packaged_food": sells_packaged_food,
        "existing_licences": existing_licences,
    }


def _render_review(d: dict, editing: bool, slot) -> None:
    model, errors = validate_all(d)
    with form_section("Review your details", "Check everything below, then save. You can edit it any time."):
        if errors:
            st.error("Some details need attention. Please go back and fix:\n\n" + "\n".join(f"- {m}" for m in errors))
        else:
            fields = model.to_db_fields()
            simple_table(["Item", "Your answer"], _summary_rows(fields))
            st.write("")
            _coverage_notice(fields["city"])

    back, cancel, _, save = st.columns([1, 1, 1.5, 1.5])
    with back:
        if secondary_button("Back", key="ob_back_review", icon_name=":material/arrow_back:"):
            st.session_state[STEP_KEY] = 2
            st.rerun()
    with cancel:
        if editing:
            secondary_button("Cancel", key="ob_cancel_review", on_click=_leave_wizard)
    with save:
        label = "Save changes" if editing else "Save profile"
        if primary_button(label, key="ob_save", icon_name=":material/save:", disabled=bool(errors)):
            try:
                with loading_state("Saving your profile..."):
                    save_business(current_user_id(), model.to_db_fields())
            except DatabaseNotConfigured:
                _show_errors(slot, [DB_NOT_CONFIGURED])
            except SQLAlchemyError:
                logger.exception("Saving business profile failed")
                _show_errors(slot, [DB_UNAVAILABLE])
            else:
                _leave_wizard()
                st.session_state[FLASH_KEY] = "Your business profile has been saved."
                st.rerun()


def _render_wizard(business: dict | None) -> None:
    editing = business is not None
    if DRAFT_KEY not in st.session_state:
        st.session_state[DRAFT_KEY] = _draft_from_business(business) if business else _empty_draft()
        st.session_state[STEP_KEY] = 0
    d = st.session_state[DRAFT_KEY]
    step = st.session_state[STEP_KEY]

    step_indicator(STEP_TITLES, step)
    error_slot = st.container()

    if step == 3:
        _render_review(d, editing, error_slot)
        return

    collected = [_step_basics, _step_location, _step_operations][step](d)

    back, cancel, _, nxt = st.columns([1, 1, 1.5, 1.5])
    with back:
        if step > 0 and secondary_button("Back", key=f"ob_back_{step}", icon_name=":material/arrow_back:"):
            d.update(collected)
            st.session_state[STEP_KEY] = step - 1
            st.rerun()
    with cancel:
        if editing:
            secondary_button("Cancel", key=f"ob_cancel_{step}", on_click=_leave_wizard)
    with nxt:
        if primary_button("Continue", key=f"ob_next_{step}", icon_name=":material/arrow_forward:"):
            d.update(collected)
            errors = validate_step(step, d)
            if errors:
                _show_errors(error_slot, errors)
            else:
                st.session_state[STEP_KEY] = step + 1
                st.rerun()


# ------------------------------------------------------------ summary
def _render_summary(business: dict) -> None:
    flash = st.session_state.pop(FLASH_KEY, None)
    if flash:
        st.success(flash)
    section_title("Your business", "This information personalises your compliance guidance.")
    simple_table(["Item", "Details"], _summary_rows(business))
    st.write("")
    _coverage_notice(business["city"])
    secondary_button("Edit profile", key="bp_edit", icon_name=":material/edit:",
                     on_click=_start_edit, args=(business,))


# ------------------------------------------------------------ page
def render() -> None:
    try:
        business = load_business(current_user_id())
    except DatabaseNotConfigured:
        page_header("Business Profile", eyebrow="Business")
        st.error(DB_NOT_CONFIGURED)
        return
    except SQLAlchemyError:
        logger.exception("Loading business profile failed")
        page_header("Business Profile", eyebrow="Business")
        st.error(DB_UNAVAILABLE)
        return

    in_wizard = business is None or st.session_state.get(MODE_KEY) == "wizard"
    if in_wizard:
        page_header(
            "Business Profile",
            "Edit your business details." if business else
            "Tell us about your food business. It takes about two minutes.",
            eyebrow="Business",
            badge=status_badge("Editing" if business else "Setup in progress", "info"),
        )
        _render_wizard(business)
    else:
        page_header(
            "Business Profile",
            "Your saved business details.",
            eyebrow="Business",
            badge=status_badge("Profile saved", "success"),
        )
        _render_summary(business)