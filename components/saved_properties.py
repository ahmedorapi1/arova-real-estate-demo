from __future__ import annotations

from datetime import date

import streamlit as st

from components.property_cards import render_property_grid
from src.config import BrandConfig
from src.i18n import t
from src.models import Project, Property
from src.pdf_export import generate_saved_properties_pdf, saved_properties_pdf_filename


@st.cache_data(show_spinner=False, max_entries=12)
def _build_saved_pdf(
    properties: tuple[Property, ...],
    brand: BrandConfig,
    projects: tuple[Project, ...],
    match_scores: tuple[tuple[str, int], ...],
    generated_on: date,
) -> bytes:
    return generate_saved_properties_pdf(
        properties,
        brand,
        generated_on,
        projects=projects,
        match_scores=dict(match_scores),
    )


def render_saved_properties_page(
    properties: list[Property],
    brand: BrandConfig,
    projects: tuple[Project, ...] = (),
    match_scores: dict[str, int] | None = None,
) -> None:
    st.markdown(
        f"""
<div class="section-head">
  <div><div class="eyebrow">{t('saved.eyebrow')}</div><h2>{t('saved.title')}</h2></div>
  <p>{t('saved.subtitle')}</p>
</div>
""",
        unsafe_allow_html=True,
    )
    if not properties:
        st.info(
            t("saved.empty")
        )
        return
    st.caption(
        t("saved.caption")
    )
    generated_on = date.today()
    with st.spinner(t("saved.preparing")):
        pdf_bytes = _build_saved_pdf(
            tuple(properties),
            brand,
            projects,
            tuple(sorted((match_scores or {}).items())),
            generated_on,
        )
    st.download_button(
        t("saved.export"),
        data=pdf_bytes,
        file_name=saved_properties_pdf_filename(brand, generated_on),
        mime="application/pdf",
        icon=":material/download:",
        type="secondary",
        key="saved_properties_pdf_download",
    )
    render_property_grid(properties, key_prefix="saved", saved_view=True)
