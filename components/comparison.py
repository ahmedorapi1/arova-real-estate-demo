from __future__ import annotations

import streamlit as st

from src.i18n import (
    comparison_summary_ar,
    delivery_ar,
    finishing_ar,
    format_area_ar,
    format_egp_ar,
    format_years_ar,
    frequency_ar,
    t,
)
from src.models import MatchResult, Property
from src.utils import safe_html


def render_comparison(items: list[Property], results: list[MatchResult]) -> None:
    st.markdown('<div id="compare"></div>', unsafe_allow_html=True)
    st.header(t("compare.title"))
    st.caption(t("compare.caption"))
    if len(items) < 2:
        st.info(t("compare.add_more"))
    score_by_id = {result.property.property_id: result.score for result in results}
    fields = [
        (t("compare.price"), lambda p: format_egp_ar(p.price)),
        (t("compare.area"), lambda p: format_area_ar(p.area_m2)),
        (t("compare.bedrooms"), lambda p: p.bedrooms),
        (t("compare.bathrooms"), lambda p: p.bathrooms),
        (t("compare.down_payment"), lambda p: format_egp_ar(p.down_payment)),
        (t("compare.installment"), lambda p: f"{format_egp_ar(p.installment_amount)} / {frequency_ar(p.installment_frequency)}"),
        (t("compare.duration"), lambda p: format_years_ar(p.installment_years)),
        (t("compare.delivery"), lambda p: delivery_ar(p.delivery_date)),
        (t("compare.finishing"), lambda p: finishing_ar(p.finishing)),
        (t("compare.location"), lambda p: p.location),
        (t("compare.match"), lambda p: f"{score_by_id[p.property_id]}%" if p.property_id in score_by_id else "—"),
    ]
    header = f"<tr><th>{t('compare.feature')}</th>" + "".join(f'<th class="ltr-content">{safe_html(item.title)}</th>' for item in items) + "</tr>"
    rows = "".join(
        "<tr><td>" + safe_html(label) + "</td>" + "".join(f"<td>{safe_html(getter(item))}</td>" for item in items) + "</tr>"
        for label, getter in fields
    )
    st.markdown(f'<div class="compare-wrap"><table class="compare-table">{header}{rows}</table></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="assistant-answer">{safe_html(comparison_summary_ar(items))}</div>', unsafe_allow_html=True)
    remove_columns = st.columns(len(items))
    for column, item in zip(remove_columns, items):
        if column.button(t("compare.remove", title=item.title), key=f"remove_compare_{item.property_id}", width="stretch"):
            st.session_state.compare_ids = [value for value in st.session_state.compare_ids if value != item.property_id]
            st.rerun()
