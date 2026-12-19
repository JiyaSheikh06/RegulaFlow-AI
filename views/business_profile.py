"""Business Profile placeholder: a disabled preview of the future form."""
import streamlit as st

from ui.components import form_section, page_header, primary_button, status_badge


def render() -> None:
    page_header(
        "Business Profile",
        "Tell us about your food business so we can personalise your compliance guidance.",
        eyebrow="Business",
        badge=status_badge("Preview only", "warning"),
    )

    with form_section(
        "Business details",
        "Layout preview. These fields are disabled and nothing is saved in this phase.",
    ):
        c1, c2 = st.columns(2)
        with c1:
            st.text_input("Business name", placeholder="e.g. Your business name", disabled=True, key="bp_name")
        with c2:
            st.selectbox(
                "Business type",
                ["Restaurant", "Cafe", "Bakery", "Other food business"],
                disabled=True,
                key="bp_type",
            )
        c3, c4 = st.columns(2)
        with c3:
            st.selectbox("City", ["Supported cities will be confirmed later"], disabled=True, key="bp_city")
        with c4:
            st.number_input("Number of staff", min_value=0, value=0, disabled=True, key="bp_staff")
        st.text_area("Business address", placeholder="Street address", disabled=True, key="bp_address")

    primary_button("Save profile", key="bp_save", icon_name=":material/save:", disabled=True)