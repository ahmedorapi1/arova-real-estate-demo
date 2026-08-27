from __future__ import annotations

import streamlit as st

from components.scroll_navigation import LEAD_FORM_TARGET, render_scroll_anchor
from src.i18n import format_egp_ar, t
from src.models import Property


def render_lead_form(item: Property | None) -> dict[str, str] | None:
    render_scroll_anchor(LEAD_FORM_TARGET)
    st.header(t("lead.title"))
    if item:
        st.caption(t("lead.item_caption", title=item.title, price=format_egp_ar(item.price)))
    else:
        st.caption(t("lead.generic_caption"))
    with st.form("lead_capture", clear_on_submit=False):
        left, right = st.columns(2)
        name = left.text_input(t("lead.name"), placeholder=t("lead.name_placeholder"))
        phone = right.text_input(t("lead.phone"), placeholder="01XXXXXXXXX")
        contact_options = [
            "",
            "Morning (9 AM-12 PM)",
            "Afternoon (12-5 PM)",
            "Evening (5-9 PM)",
        ]
        contact_labels = {
            "": "",
            "Morning (9 AM-12 PM)": t("lead.morning"),
            "Afternoon (12-5 PM)": t("lead.afternoon"),
            "Evening (5-9 PM)": t("lead.evening"),
        }
        preferred = st.selectbox(
            t("lead.contact_time"),
            contact_options,
            format_func=contact_labels.get,
        )
        consent = st.checkbox(t("lead.consent"))
        submitted = st.form_submit_button(t("lead.submit"), width="stretch")
    if submitted:
        if not consent:
            st.warning(t("lead.consent_warning"))
            return None
        return {"name": name, "phone": phone, "preferred_contact_time": preferred}
    return None
