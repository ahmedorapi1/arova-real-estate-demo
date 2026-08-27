from __future__ import annotations

import streamlit as st

from components.property_cards import render_property_grid
from src.i18n import t
from src.models import Property


INITIAL_PROPERTY_COUNT = 12
PROPERTY_PAGE_INCREMENT = 12


def _load_more_properties(total: int) -> None:
    current = int(st.session_state.get("properties_visible_count", INITIAL_PROPERTY_COUNT))
    st.session_state.properties_visible_count = min(
        total,
        current + PROPERTY_PAGE_INCREMENT,
    )


def render_all_properties_page(properties: list[Property]) -> None:
    st.session_state.setdefault("properties_visible_count", INITIAL_PROPERTY_COUNT)
    visible_count = min(
        int(st.session_state.properties_visible_count),
        len(properties),
    )
    st.markdown(
        f"""
<div class="section-head">
  <div><div class="eyebrow">{t('properties.eyebrow')}</div><h2>{t('properties.title')}</h2></div>
  <p>{t('properties.count', count=len(properties))}</p>
</div>
""",
        unsafe_allow_html=True,
    )
    if not properties:
        st.info(t("properties.empty"))
        return
    render_property_grid(
        properties[:visible_count],
        key_prefix="all_properties",
    )
    if visible_count < len(properties):
        st.button(
            t("properties.load_more"),
            key="load_more_properties",
            on_click=_load_more_properties,
            args=(len(properties),),
            width="stretch",
        )
