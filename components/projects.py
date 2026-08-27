from __future__ import annotations

import streamlit as st

from components.property_cards import render_property_grid
from src.i18n import project_list_ar, project_text_ar, t, use_arabic_response
from src.knowledge import (
    answer_project_inventory_question,
    answer_project_question,
    is_project_inventory_question,
)
from src.matching import available_properties
from src.models import Project, Property
from src.utils import safe_html


def _open_project(project_id: str) -> None:
    st.session_state.selected_project_id = project_id
    st.query_params["view"] = "project"
    st.query_params["project"] = project_id


def _back_to_projects() -> None:
    st.query_params["view"] = "projects"
    if "project" in st.query_params:
        del st.query_params["project"]


def _project_card_markup(project: Project) -> str:
    image = project.project_image_urls[0] if project.project_image_urls else ""
    amenities = project_list_ar(project.amenities[:3])
    return f"""
<article class="property-card" style="min-height:420px">
  <div class="property-image-wrap" style="height:190px">
    <img class="property-image" src="{safe_html(image)}" alt="{safe_html(project.project_name)}" loading="lazy">
  </div>
  <div class="property-body">
    <div class="property-title">{safe_html(project.project_name)}</div>
    <div class="property-location">⌖ <bdi>{safe_html(project.location)}</bdi> · <bdi>{safe_html(project.developer)}</bdi></div>
    <p style="font-size:.84rem;color:#6B7280">{safe_html(project_text_ar(project.description))}</p>
    <div style="font-size:.77rem;color:#4B5563">{safe_html(amenities)}</div>
  </div>
</article>
"""


def render_projects_page(projects: list[Project]) -> None:
    st.markdown(
        f"""
<div class="section-head">
  <div><div class="eyebrow">{t('projects.eyebrow')}</div><h2>{t('projects.title')}</h2></div>
  <p>{t('projects.subtitle')}</p>
</div>
""",
        unsafe_allow_html=True,
    )
    columns = st.columns(min(3, max(1, len(projects))), gap="medium")
    for index, project in enumerate(projects):
        with columns[index % len(columns)]:
            st.markdown(_project_card_markup(project), unsafe_allow_html=True)
            st.button(
                t("projects.view"),
                key=f"view_project_{project.project_id}",
                on_click=_open_project,
                args=(project.project_id,),
                width="stretch",
            )


def _render_project_chat(project: Project, properties: list[Property]) -> None:
    st.markdown(
        f'<div class="section-head"><div><div class="eyebrow">{t("projects.assistant")}</div><h2>{t("projects.ask_title")}</h2></div></div>',
        unsafe_allow_html=True,
    )
    with st.form(f"project_chat_{project.project_id}", clear_on_submit=True):
        question = st.text_input(
            t("projects.question"),
            placeholder=t("projects.placeholder"),
        )
        submitted = st.form_submit_button(t("projects.ask"), width="stretch")

    if submitted:
        if not question.strip():
            st.warning(t("projects.empty_question"))
        else:
            arabic = use_arabic_response(question)
            if is_project_inventory_question(question):
                answer, matches = answer_project_inventory_question(
                    question,
                    project,
                    properties,
                    arabic=arabic,
                )
            else:
                answer = answer_project_question(question, project, arabic=arabic)
                matches = []
            answers = dict(st.session_state.get("project_answers", {}))
            answers[project.project_id] = answer
            st.session_state.project_answers = answers
            chat_matches = dict(st.session_state.get("project_chat_matches", {}))
            chat_matches[project.project_id] = matches
            st.session_state.project_chat_matches = chat_matches

    answer = st.session_state.get("project_answers", {}).get(project.project_id)
    if answer:
        st.markdown(
            f'<div class="assistant-answer">{safe_html(answer)}</div>',
            unsafe_allow_html=True,
        )
    matches = st.session_state.get("project_chat_matches", {}).get(project.project_id, [])
    if matches:
        st.markdown(f"### {t('projects.matches')}")
        render_property_grid(matches[:3], key_prefix=f"project_chat_{project.project_id}")


def render_project_details_page(
    project: Project,
    properties: list[Property],
) -> None:
    st.session_state.selected_project_id = project.project_id
    title, back = st.columns([6, 1])
    with title:
        st.markdown(f'<div class="detail-kicker">{t("projects.details")}</div>', unsafe_allow_html=True)
        st.header(project.project_name)
    back.button(
        t("projects.all"),
        key=f"back_projects_{project.project_id}",
        on_click=_back_to_projects,
        width="stretch",
    )

    if project.project_image_urls:
        gallery = st.columns([1.7, 1] if len(project.project_image_urls) > 1 else [1], gap="small")
        gallery[0].image(project.project_image_urls[0], width="stretch")
        if len(project.project_image_urls) > 1:
            gallery[1].image(project.project_image_urls[1], width="stretch")

    overview, details = st.columns([1.15, .85], gap="large")
    with overview:
        st.markdown(
            f"""
<div class="project-hero">
  <div class="property-location">⌖ <bdi>{safe_html(project.location)}</bdi> · <bdi>{safe_html(project.developer)}</bdi></div>
  <h3>{t('projects.about')}</h3>
  <p>{safe_html(project_text_ar(project.description))}</p>
  <p><strong>{t('projects.amenities')}</strong><br>{safe_html(project_list_ar(project.amenities))}</p>
</div>
""",
            unsafe_allow_html=True,
        )
    with details:
        st.markdown(
            f"""
<div class="project-panel">
  <h3>{t('projects.info')}</h3>
  <div class="financial-row"><span>{t('projects.developer')}</span><strong><bdi>{safe_html(project.developer)}</bdi></strong></div>
  <div class="financial-row"><span>{t('projects.location')}</span><strong><bdi>{safe_html(project.location)}</bdi></strong></div>
  <div class="financial-row"><span>{t('projects.delivery')}</span><strong>{safe_html(project_text_ar(project.delivery_information))}</strong></div>
  <div class="financial-row"><span>{t('projects.reservation')}</span><strong>{safe_html(project_text_ar(project.reservation_information))}</strong></div>
  <div class="financial-row"><span>{t('projects.maintenance')}</span><strong>{safe_html(project_text_ar(project.maintenance_information))}</strong></div>
</div>
""",
            unsafe_allow_html=True,
        )

    _render_project_chat(project, properties)

    units = [
        item
        for item in available_properties(properties)
        if item.project_id == project.project_id
    ]
    st.markdown(
        f'<div class="section-head"><div><div class="eyebrow">{t("projects.inventory")}</div><h2>{t("projects.available_units")}</h2></div><p>{t("projects.available_only")}</p></div>',
        unsafe_allow_html=True,
    )
    if units:
        render_property_grid(units, key_prefix=f"project_units_{project.project_id}")
    else:
        st.info(t("projects.no_units"))
