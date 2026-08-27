from __future__ import annotations

import streamlit as st

from src.i18n import (
    delivery_ar,
    finishing_ar,
    format_area_ar,
    format_egp_ar,
    format_years_ar,
    frequency_ar,
    match_label_ar,
    property_type_ar,
    project_list_ar,
    project_text_ar,
    status_ar,
    t,
    translate_reason,
    translate_relaxation,
)
from src.matching import payment_summary
from src.models import MatchResult, Project, Property
from src.saved_properties import is_property_saved, toggle_saved_property
from src.utils import safe_html

from components.scroll_navigation import (
    LEAD_FORM_TARGET,
    PROPERTY_DETAILS_TARGET,
    SEARCH_RESULTS_TARGET,
    cancel_scroll,
    render_requested_scroll,
    render_scroll_anchor,
    request_scroll,
)


INTEREST_CTA_LABEL = t("card.interest")


def _card_markup(
    item: Property,
    result: MatchResult | None,
    badge: str,
    *,
    status_badge: bool = False,
) -> str:
    score = (
        f'<span class="match-score">{t("card.match", score=result.score)}</span>'
        if result
        else ""
    )
    relaxation = ""
    if result and result.relaxed_constraints:
        details = " · ".join(
            translate_relaxation(detail) for detail in result.relaxed_constraints
        )
        relaxation = (
            '<div class="relax-note">'
            + safe_html(t("card.closest", details=details))
            + "</div>"
        )
    image = item.cover_image_url or "https://placehold.co/1200x800/F0ECE6/0F172A?text=Property"
    badge_class = "card-badge status-alert" if status_badge and item.status != "Available" else "card-badge"
    return f"""
<article class="property-card">
  <div class="property-image-wrap">
    <img class="property-image" src="{safe_html(image)}" alt="{safe_html(item.title)}" loading="lazy">
    <span class="{badge_class}">✦ {safe_html(badge)}</span>{score}
  </div>
  <div class="property-body">
    <div class="property-title">{safe_html(item.title)}</div>
    <div class="property-location">⌖ <bdi>{safe_html(item.location)}</bdi> · {safe_html(property_type_ar(item.property_type))}</div>
    <div class="property-facts"><span>▱ {t('card.bedrooms', count=item.bedrooms)}</span><span>◫ {t('card.bathrooms', count=item.bathrooms)}</span><span>⌗ <bdi>{safe_html(format_area_ar(item.area_m2))}</bdi></span></div>
    <div class="property-price"><bdi>{safe_html(format_egp_ar(item.price))}</bdi></div>
    <div class="payment-grid">
      <div><span>{t('card.down_payment')}</span><strong><bdi>{safe_html(format_egp_ar(item.down_payment))}</bdi></strong></div>
      <div><span>{t('card.installment')}</span><strong><bdi>{safe_html(format_egp_ar(item.installment_amount))}</bdi> / {safe_html(frequency_ar(item.installment_frequency))}</strong></div>
    </div>{relaxation}
  </div>
</article>
"""


def _toggle_compare(property_id: str) -> None:
    compared = list(st.session_state.get("compare_ids", []))
    if property_id in compared:
        compared.remove(property_id)
    elif len(compared) < 3:
        compared.append(property_id)
    else:
        st.toast(t("card.compare_limit"))
    st.session_state.compare_ids = compared


def _record_view(property_id: str) -> None:
    viewed = list(st.session_state.get("viewed_property_ids", []))
    if property_id not in viewed:
        viewed.append(property_id)
    st.session_state.viewed_property_ids = viewed[-12:]


def _begin_interest(property_id: str) -> None:
    _record_view(property_id)
    st.session_state.interested_property_id = property_id
    st.session_state.lead_success = False
    st.session_state.lead_notification_status = None
    cancel_scroll(SEARCH_RESULTS_TARGET)
    cancel_scroll(PROPERTY_DETAILS_TARGET)
    request_scroll(LEAD_FORM_TARGET)


def render_property_grid(
    items: list[Property] | list[MatchResult],
    *,
    key_prefix: str,
    featured: bool = False,
    saved_view: bool = False,
) -> None:
    columns = st.columns(min(3, max(1, len(items))), gap="medium")
    for index, value in enumerate(items):
        result = None if isinstance(value, Property) else value
        item = value if isinstance(value, Property) else value.property
        badge = (
            status_ar(item.status)
            if saved_view
            else (
                t("card.featured")
                if featured
                else (match_label_ar(result.label) if result else t("card.available"))
            )
        )
        with columns[index % len(columns)]:
            st.markdown(
                _card_markup(item, result, badge, status_badge=saved_view),
                unsafe_allow_html=True,
            )
            action_columns = st.columns([1.2, 1, 1.15], gap="small")
            if action_columns[0].button(t("card.view_details"), key=f"{key_prefix}_detail_{item.property_id}", width="stretch"):
                _record_view(item.property_id)
                st.session_state.selected_property_id = item.property_id
                cancel_scroll(SEARCH_RESULTS_TARGET)
                cancel_scroll(LEAD_FORM_TARGET)
                request_scroll(PROPERTY_DETAILS_TARGET)
                st.rerun()
            compare_label = t("card.added") if item.property_id in st.session_state.get("compare_ids", []) else t("card.compare")
            if action_columns[1].button(compare_label, key=f"{key_prefix}_compare_{item.property_id}", width="stretch"):
                _toggle_compare(item.property_id)
                st.rerun()
            if action_columns[2].button(INTEREST_CTA_LABEL, key=f"{key_prefix}_interest_{item.property_id}", width="stretch"):
                _begin_interest(item.property_id)
                st.rerun()
            saved = is_property_saved(item.property_id)
            save_label = t("card.remove_saved") if saved_view and saved else (t("card.saved") if saved else t("card.save"))
            save_icon = ":material/bookmark:" if saved else ":material/bookmark_border:"
            state = "active" if saved else "idle"
            with st.container(key=f"saved_control_{state}_{key_prefix}_{item.property_id}"):
                st.button(
                    save_label,
                    key=f"{key_prefix}_save_{item.property_id}",
                    icon=save_icon,
                    on_click=toggle_saved_property,
                    args=(item.property_id,),
                    width="stretch",
                    help=(t("card.remove_help") if saved else t("card.save_help")),
                )


def render_property_details(
    item: Property, project: Project | None, result: MatchResult | None
) -> None:
    render_scroll_anchor(PROPERTY_DETAILS_TARGET)
    heading, close = st.columns([6, 1])
    with heading:
        st.markdown(f'<div class="detail-kicker">{t("details.kicker")}</div>', unsafe_allow_html=True)
        st.header(item.title)
    if close.button(t("details.close"), key=f"close_detail_{item.property_id}", width="stretch"):
        st.session_state.selected_property_id = None
        st.rerun()

    gallery = [item.cover_image_url, *item.image_urls]
    gallery = list(dict.fromkeys(url for url in gallery if url))
    if gallery:
        image_columns = st.columns([2, 1] if len(gallery) > 1 else [1])
        image_columns[0].image(gallery[0], width="stretch")
        if len(gallery) > 1:
            image_columns[1].image(gallery[1], width="stretch")

    info, finance = st.columns([1.05, .95], gap="large")
    with info:
        st.markdown(
            f"""
<div class="detail-shell">
  <div class="property-location">⌖ <bdi>{safe_html(item.location)}</bdi> · {safe_html(property_type_ar(item.property_type))}</div>
  <div class="property-facts"><span>{t('card.bedrooms', count=item.bedrooms)}</span><span>{t('card.bathrooms', count=item.bathrooms)}</span><span><bdi>{safe_html(format_area_ar(item.area_m2))}</bdi></span></div>
  <div class="financial-row"><span>{t('details.delivery')}</span><strong>{safe_html(delivery_ar(item.delivery_date))}</strong></div>
  <div class="financial-row"><span>{t('details.finishing')}</span><strong>{safe_html(finishing_ar(item.finishing))}</strong></div>
  <div class="financial-row"><span>{t('details.availability')}</span><strong>{safe_html(status_ar(item.status))}</strong></div>
</div>
""",
            unsafe_allow_html=True,
        )
    with finance:
        payment = payment_summary(item)
        st.markdown(
            f"""
<div class="financial-panel"><h3>{t('details.payment_plan')}</h3>
  <div class="financial-row"><span>{t('details.price')}</span><strong><bdi>{safe_html(format_egp_ar(payment['price']))}</bdi></strong></div>
  <div class="financial-row"><span>{t('card.down_payment')}</span><strong><bdi>{safe_html(format_egp_ar(payment['down_payment']))}</bdi></strong></div>
  <div class="financial-row"><span>{t('details.remaining')}</span><strong><bdi>{safe_html(format_egp_ar(payment['remaining_balance']))}</bdi></strong></div>
  <div class="financial-row"><span>{t('details.official_installment')}</span><strong><bdi>{safe_html(format_egp_ar(payment['installment_amount']))}</bdi> / {safe_html(frequency_ar(str(payment['frequency'])))}</strong></div>
  <div class="financial-row"><span>{t('details.duration')}</span><strong><bdi>{safe_html(format_years_ar(item.installment_years))}</bdi></strong></div>
</div>
""",
            unsafe_allow_html=True,
        )
    lower_columns = st.columns(2, gap="large")
    with lower_columns[0]:
        reasons = result.reasons if result else ("Available in the current collection",)
        reason_html = "".join(f'<div class="check-row">{safe_html(translate_reason(reason))}</div>' for reason in reasons)
        st.markdown(f'<div class="match-panel"><h3>{t("details.why")}</h3>{reason_html}</div>', unsafe_allow_html=True)
    with lower_columns[1]:
        if project:
            amenities = project_list_ar(project.amenities[:5])
            st.markdown(
                f'<div class="project-panel"><h3 class="ltr-content">{safe_html(project.project_name)}</h3><p>{safe_html(project_text_ar(project.description))}</p><p><strong>{t("details.amenities")}:</strong> {safe_html(amenities)}</p></div>',
                unsafe_allow_html=True,
            )
    actions = st.columns(2)
    if actions[0].button(INTEREST_CTA_LABEL, key=f"detail_interest_{item.property_id}", type="primary", width="stretch"):
        _begin_interest(item.property_id)
        st.rerun()
    if actions[1].button(t("details.add_compare"), key=f"detail_compare_{item.property_id}", width="stretch"):
        _toggle_compare(item.property_id)
        st.rerun()
    render_requested_scroll(PROPERTY_DETAILS_TARGET)
