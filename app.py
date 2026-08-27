from __future__ import annotations

import streamlit as st

from components.all_properties import render_all_properties_page
from components.ask_nova import render_ask_nova
from components.comparison import render_comparison
from components.lead_form import render_lead_form
from components.projects import render_project_details_page, render_projects_page
from components.property_cards import render_property_details, render_property_grid
from components.saved_properties import render_saved_properties_page
from components.scroll_navigation import (
    LEAD_FORM_TARGET,
    PROPERTY_DETAILS_TARGET,
    SEARCH_RESULTS_TARGET,
    cancel_scroll,
    render_requested_scroll,
    render_scroll_anchor,
    request_scroll,
    scroll_state_defaults,
)
from components.theme import inject_theme, render_header
from src.comparison import find_match_result
from src.config import get_config
from src.email_service import NullEmailNotifier, make_email_notifier
from src.i18n import (
    format_area_ar,
    format_egp_ar,
    property_type_ar,
    t,
    use_arabic_response,
)
from src.leads import LeadSaveError, LeadService
from src.llm import LLMError, extract_requirements
from src.matching import available_properties, search_properties
from src.models import (
    LOWEST_DOWN_PAYMENT_PREFERENCE,
    MatchResult,
    Project,
    Property,
    Requirements,
)
from src.quick_filters import (
    QUICK_FILTERS,
    QUICK_FILTER_BY_ID,
    merge_query_and_quick_requirements,
    normalize_quick_filter_ids,
    toggle_quick_filter_id,
)
from src.refinement import (
    PendingFollowUp,
    apply_follow_up_answer,
    build_pending_follow_up,
    contains_arabic,
)
from src.saved_properties import (
    resolve_saved_properties,
    set_saved_property_ids,
    sync_saved_properties_storage,
)
from src.sheets import InventoryRepository, make_repository
from src.utils import get_logger, safe_html


CONFIG = get_config()
logger = get_logger(__name__)

st.set_page_config(
    page_title=f"{CONFIG.brand.short_name} | لاقي الوحدة المناسبة ليك",
    page_icon="⌂",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_theme(CONFIG.brand)


@st.cache_resource(show_spinner=False)
def get_repository() -> InventoryRepository:
    return make_repository(CONFIG)


@st.cache_data(ttl=CONFIG.inventory_cache_ttl, show_spinner=False)
def load_inventory() -> tuple[list[Property], list[Project]]:
    repository = get_repository()
    return repository.load_properties(), repository.load_projects()


def initialize_session() -> None:
    defaults = {
        "requirements": Requirements(),
        "match_results": [],
        "compare_ids": [],
        "viewed_property_ids": [],
        "selected_property_id": None,
        "selected_project_id": None,
        "interested_property_id": None,
        "pending_follow_up": None,
        "last_refinement": None,
        "has_searched": False,
        "lead_success": False,
        "lead_notification_status": None,
        "project_answers": {},
        "project_chat_matches": {},
        "conversation": [],
        "quick_filter_ids": [],
        "properties_visible_count": 12,
        **scroll_state_defaults(),
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def toggle_home_quick_filter(filter_id: str) -> None:
    cancel_scroll(LEAD_FORM_TARGET)
    cancel_scroll(PROPERTY_DETAILS_TARGET)
    st.session_state.quick_filter_ids = toggle_quick_filter_id(
        st.session_state.get("quick_filter_ids", []),
        filter_id,
    )


def clear_home_quick_filters() -> None:
    cancel_scroll(LEAD_FORM_TARGET)
    cancel_scroll(PROPERTY_DETAILS_TARGET)
    st.session_state.quick_filter_ids = []


def open_all_properties() -> None:
    st.session_state.selected_property_id = None
    st.query_params["view"] = "properties"
    if "project" in st.query_params:
        del st.query_params["project"]


def requirements_summary(requirements: Requirements) -> str:
    parts: list[str] = []
    if requirements.property_type:
        parts.append(property_type_ar(requirements.property_type))
    if requirements.location:
        parts.append(requirements.location)
    if requirements.bedrooms is not None:
        parts.append(f"{requirements.bedrooms} غرف نوم")
    if requirements.area_min:
        parts.append(f"مساحة من {format_area_ar(requirements.area_min)}")
    if requirements.budget_max:
        parts.append(f"سعر لحد {format_egp_ar(requirements.budget_max)}")
    if requirements.down_payment_max:
        parts.append(f"مقدم لحد {format_egp_ar(requirements.down_payment_max)}")
    if requirements.installment_max:
        parts.append(f"قسط لحد {format_egp_ar(requirements.installment_max)}")
    if LOWEST_DOWN_PAYMENT_PREFERENCE in requirements.other_preferences:
        parts.append("الأولوية لأقل مقدم مسجل")
    return " · ".join(parts) or t("search.summary_empty")


def _refinement_display(requirements: Requirements, field: str, fallback: str) -> str:
    value = getattr(requirements, field)
    if field in {"budget_max", "down_payment_max", "installment_max"}:
        return format_egp_ar(value)
    return str(value or fallback).strip()


def perform_search(
    query: str,
    properties: list[Property],
    *,
    pending: PendingFollowUp | None = None,
    preserve_existing: bool = False,
    quick_filter_ids: tuple[str, ...] = (),
) -> bool:
    selected_quick_filters = normalize_quick_filter_ids(quick_filter_ids)
    if not query.strip() and not selected_quick_filters:
        st.warning(t("search.empty"))
        return False
    locations = sorted({item.location for item in properties})
    try:
        with st.spinner(t("search.updating") if pending else t("search.finding")):
            if pending:
                requirements = apply_follow_up_answer(
                    st.session_state.requirements,
                    pending,
                    query,
                    known_locations=locations,
                )
            else:
                if query.strip():
                    requirements = extract_requirements(
                        query,
                        known_locations=locations,
                        existing=st.session_state.requirements if preserve_existing else None,
                    )
                else:
                    requirements = Requirements()
                if selected_quick_filters:
                    requirements = merge_query_and_quick_requirements(
                        requirements,
                        selected_quick_filters,
                    )
            results, used_relaxation = search_properties(properties, requirements)
    except ValueError as exc:
        st.warning(str(exc))
        return False
    except LLMError as exc:
        logger.warning("Property assistant request failed: %s", exc)
        st.error(exc.public_message)
        return False

    st.session_state.requirements = requirements
    st.session_state.match_results = results
    st.session_state.has_searched = True
    st.session_state.pending_follow_up = build_pending_follow_up(requirements)
    st.session_state.selected_property_id = None
    cancel_scroll(LEAD_FORM_TARGET)
    cancel_scroll(PROPERTY_DETAILS_TARGET)
    request_scroll(SEARCH_RESULTS_TARGET)
    arabic_response = not query.strip() or use_arabic_response(query)
    if pending:
        display_value = _refinement_display(requirements, pending.field, query)
        st.session_state.last_refinement = {
            "field": pending.field,
            "value": display_value,
        }
        consultant_text = (
            t("search.refined_consultant", value=display_value)
            if arabic_response
            else f"Updated recommendations with {pending.field.replace('_', ' ')}: {display_value}."
        )
    else:
        st.session_state.last_refinement = None
        if arabic_response:
            consultant_text = t(
                "search.closest_consultant" if used_relaxation else "search.exact_consultant"
            )
        else:
            consultant_text = (
                "I found the closest available options and clearly marked any adjusted preference."
                if used_relaxation
                else "I found the strongest available matches for your preferences."
            )
    prior_conversation = (
        st.session_state.conversation if pending or preserve_existing else []
    )
    customer_text = query.strip()
    if selected_quick_filters:
        selected_labels = [
            t(QUICK_FILTER_BY_ID[filter_id].label_key)
            for filter_id in selected_quick_filters
        ]
        quick_text = "اختيارات البحث السريع: " + "، ".join(selected_labels)
        customer_text = f"{customer_text} | {quick_text}" if customer_text else quick_text
    st.session_state.conversation = [
        *prior_conversation,
        {"role": "customer", "text": customer_text},
        {"role": "consultant", "text": consultant_text},
    ][-10:]
    return True


def _conversation_uses_arabic() -> bool:
    customer_messages = [
        item.get("text", "")
        for item in st.session_state.conversation
        if item.get("role") == "customer"
    ]
    if not customer_messages:
        return True
    return use_arabic_response(customer_messages[-1])


def render_refinement_inputs(properties: list[Property]) -> None:
    pending: PendingFollowUp | None = st.session_state.pending_follow_up
    arabic = _conversation_uses_arabic()
    if pending:
        question = pending.localized_question(arabic=arabic)
        placeholder = pending.localized_placeholder(arabic=arabic)
        st.markdown(
            f'<div class="assistant-answer"><strong>{t("followup.intro")}</strong><br>{safe_html(question)}</div>',
            unsafe_allow_html=True,
        )
        with st.form(f"follow_up_{pending.field}", clear_on_submit=True):
            answer = st.text_input(
                question,
                label_visibility="collapsed",
                placeholder=placeholder,
                key=f"follow_up_value_{pending.field}",
            )
            submitted = st.form_submit_button(t("followup.update"), width="stretch")
        if submitted and perform_search(answer, properties, pending=pending):
            st.rerun()
        st.caption(t("followup.caption"))

    chat_placeholder = (
        pending.localized_placeholder(arabic=arabic)
        if pending
        else t("followup.chat_placeholder")
    )
    with st.container(key="recommendation_chat_shell"):
        chat_answer = st.chat_input(chat_placeholder, key="recommendation_chat")
    if chat_answer:
        if perform_search(
            chat_answer,
            properties,
            pending=pending,
            preserve_existing=True,
        ):
            st.rerun()


def safe_notifier():
    try:
        return make_email_notifier(CONFIG)
    except Exception as exc:
        logger.error(
            "Gmail notifier initialization failed | operation=gmail.client.initialize | exception_type=%s | reason=unexpected_initialization_error",
            type(exc).__name__,
        )
        return NullEmailNotifier(
            status="invalid_gmail_credentials",
            recipient=CONFIG.brand.company_email,
        )


def render_home(
    all_properties: list[Property],
    featured: list[Property],
) -> None:
    hero_left, hero_right = st.columns([1.08, .92], gap="large", vertical_alignment="top")
    with hero_left:
        st.markdown(
            f"""
<div class="hero-copy">
  <div class="eyebrow">{t('hero.eyebrow')}</div>
  <h1>{t('hero.title')}</h1>
  <p>{t('hero.body')}</p>
</div>
""",
            unsafe_allow_html=True,
        )
        st.markdown(f'<div class="search-label">{t("hero.search_label")}</div>', unsafe_allow_html=True)
        query = st.text_area(
            "طلب الوحدة",
            key="property_query",
            label_visibility="collapsed",
            placeholder=t("hero.search_placeholder"),
            height=92,
        )
        with st.container(key="home_quick_prompts"):
            st.caption(t("hero.quick"))
            quick_columns = st.columns(4, gap="small")
            selected_ids = set(st.session_state.quick_filter_ids)
            for column, quick_filter in zip(quick_columns, QUICK_FILTERS):
                selected = quick_filter.filter_id in selected_ids
                state = "active" if selected else "idle"
                with column.container(key=f"quick_filter_{state}_{quick_filter.filter_id}"):
                    st.button(
                        ("✓ " if selected else "") + t(quick_filter.label_key),
                        key=f"quick_filter_{quick_filter.filter_id}",
                        on_click=toggle_home_quick_filter,
                        args=(quick_filter.filter_id,),
                        width="stretch",
                        help=(t("quick.selected") if selected else None),
                    )
            filter_actions = st.columns([1, 2.4], gap="small")
            filter_actions[0].button(
                t("quick.clear"),
                key="clear_quick_filters",
                on_click=clear_home_quick_filters,
                disabled=not bool(selected_ids),
                width="stretch",
            )
            with filter_actions[1].container(key="quick_search_cta"):
                submitted = st.button(
                    t("hero.search_cta"),
                    key="run_combined_property_search",
                    type="primary",
                    width="stretch",
                )

    with hero_right:
        hero_image = featured[0].cover_image_url if featured else ""
        st.markdown(
            f"""
<div class="hero-photo" style="background-image:url('{safe_html(hero_image)}')">
  <div class="hero-badge"><strong>{t('hero.priority_title')}</strong><span>{t('hero.priority_body')}</span></div>
</div>
""",
            unsafe_allow_html=True,
        )
        if CONFIG.data_mode == "demo":
            st.markdown(
                f'<div class="demo-note">{t("hero.demo")}</div>',
                unsafe_allow_html=True,
            )

    if submitted:
        if perform_search(
            st.session_state.get("property_query", ""),
            all_properties,
            quick_filter_ids=tuple(st.session_state.quick_filter_ids),
        ):
            st.rerun()

    st.markdown('<div id="properties"></div>', unsafe_allow_html=True)
    if st.session_state.has_searched:
        render_scroll_anchor(SEARCH_RESULTS_TARGET)
        refinement = st.session_state.last_refinement
        heading = (
            t("search.updated", value=safe_html(refinement["value"]))
            if refinement
            else t("search.strongest")
        )
        st.markdown(
            f'<div class="section-head home-section-head"><div><div class="eyebrow">{t("search.selected_eyebrow")}</div><h2>{heading}</h2></div></div>',
            unsafe_allow_html=True,
        )
        st.caption(requirements_summary(st.session_state.requirements))
        results: list[MatchResult] = st.session_state.match_results
        if results:
            if any(result.relaxed_constraints for result in results):
                st.info(
                    t("search.relaxed")
                )
            render_property_grid(results, key_prefix="match")
        else:
            st.info(t("search.none"))
        render_refinement_inputs(all_properties)
    st.markdown(
        f'<div class="section-head home-section-head"><div><div class="eyebrow">{t("featured.eyebrow")}</div><h2>{t("featured.title")}</h2></div><p>{t("featured.subtitle")}</p></div>',
        unsafe_allow_html=True,
    )
    if featured:
        render_property_grid(featured, key_prefix="featured", featured=True)
        st.button(
            t("featured.view_all"),
            key="view_all_properties",
            on_click=open_all_properties,
            width="stretch",
        )


def render_property_context(
    property_by_id: dict[str, Property],
    project_by_id: dict[str, Project],
) -> None:
    selected_id = st.session_state.selected_property_id
    if selected_id and selected_id in property_by_id:
        selected_property = property_by_id[selected_id]
        selected_result = find_match_result(st.session_state.match_results, selected_id)
        render_property_details(
            selected_property,
            project_by_id.get(selected_property.project_id),
            selected_result,
        )

    compare_items = [
        property_by_id[value]
        for value in st.session_state.compare_ids
        if value in property_by_id
    ]
    if compare_items:
        render_comparison(compare_items, st.session_state.match_results)


def render_lead_capture(property_by_id: dict[str, Property]) -> None:
    interested_id = st.session_state.interested_property_id
    interested_property = property_by_id.get(interested_id) if interested_id else None
    if not interested_id:
        return
    if st.session_state.lead_success:
        notification_status = st.session_state.get("lead_notification_status")
        if notification_status == "sent":
            st.success(t("lead.success"))
        elif notification_status == "not_configured":
            st.info(t("lead.saved_email_not_configured"))
        else:
            st.warning(t("lead.saved_email_failed"))
        if interested_property:
            st.markdown(f"**{t('lead.selected')}** <bdi>{safe_html(interested_property.title)}</bdi>", unsafe_allow_html=True)
        return

    payload = render_lead_form(interested_property)
    render_requested_scroll(LEAD_FORM_TARGET)
    if not payload:
        return
    match_result = find_match_result(st.session_state.match_results, interested_id)
    service = LeadService(get_repository(), safe_notifier())
    customer_messages = [
        item.get("text", "")
        for item in st.session_state.conversation
        if item.get("role") == "customer"
    ]
    try:
        result = service.submit(
            name=payload["name"],
            phone=payload["phone"],
            preferred_contact_time=payload["preferred_contact_time"],
            requirements=st.session_state.requirements,
            interested_property=interested_property,
            match_result=match_result,
            compared_property_ids=st.session_state.compare_ids,
            viewed_property_ids=st.session_state.viewed_property_ids,
            saved_property_ids=st.session_state.saved_property_ids,
            selected_project_id=st.session_state.selected_project_id,
            conversation_messages=customer_messages,
        )
    except ValueError as exc:
        message = {
            "Please enter your name.": t("lead.name_required"),
            "Please enter a valid phone number.": t("lead.phone_invalid"),
        }.get(str(exc), str(exc))
        st.warning(message)
    except LeadSaveError:
        st.error(t("lead.failed"))
    else:
        st.session_state.lead_success = True
        st.session_state.lead_notification_status = result.notification_status
        st.rerun()


def render_footer() -> None:
    st.markdown(
        f"""
<footer id="contact" class="footer-shell">
  <div class="footer-grid">
    <div><div class="brand-name" style="color:white">{safe_html(CONFIG.brand.company_name)}</div><p>{safe_html(CONFIG.brand.description)}</p></div>
    <div><strong>{t('footer.contact')}</strong><p>{t('footer.location')}: <bdi>{safe_html(CONFIG.brand.location)}</bdi><br>{t('footer.phone')}: <bdi>{safe_html(CONFIG.brand.phone)}</bdi></p></div>
    <div><strong>{t('footer.email')}</strong><p><bdi>{safe_html(CONFIG.brand.company_email)}</bdi></p><small>{t('footer.disclaimer')}</small></div>
  </div>
</footer>
""",
        unsafe_allow_html=True,
    )


def query_param(name: str, default: str = "") -> str:
    value = st.query_params.get(name, default)
    return str(value[0] if isinstance(value, list) and value else value)


initialize_session()
sync_saved_properties_storage()
st.markdown('<div id="top"></div>', unsafe_allow_html=True)

try:
    all_properties, projects = load_inventory()
except Exception:
    logger.exception("Inventory loading failed")
    render_header(CONFIG.brand, saved_count=len(st.session_state.saved_property_ids))
    st.error(t("inventory.failed"))
    st.markdown(
        t(
            "inventory.contact",
            company=CONFIG.brand.company_name,
            phone=CONFIG.brand.phone,
            email=CONFIG.brand.company_email,
        )
    )
    st.stop()

available = available_properties(all_properties)
project_by_id = {project.project_id: project for project in projects}
property_by_id = {item.property_id: item for item in all_properties}
featured = [item for item in available if item.featured][:3] or available[:3]
saved_properties, missing_saved_ids = resolve_saved_properties(
    st.session_state.saved_property_ids,
    all_properties,
)
if missing_saved_ids:
    logger.warning("Ignoring saved property IDs missing from current inventory: %s", missing_saved_ids)
    set_saved_property_ids([item.property_id for item in saved_properties])
    st.rerun()

view = query_param("view", "home")
if view not in {"home", "properties", "projects", "project", "saved"}:
    view = "home"
project_id = query_param("project")
if view == "project" and project_id not in project_by_id:
    view = "projects"

render_header(CONFIG.brand, view, saved_count=len(saved_properties))
if view == "home":
    render_home(all_properties, featured)
elif view == "properties":
    render_all_properties_page(available)
elif view == "projects":
    render_projects_page(projects)
elif view == "saved":
    saved_match_scores = {
        result.property.property_id: result.score
        for result in st.session_state.match_results
        if result.property.property_id in {item.property_id for item in saved_properties}
    }
    render_saved_properties_page(
        saved_properties,
        CONFIG.brand,
        tuple(projects),
        saved_match_scores,
    )
else:
    render_project_details_page(project_by_id[project_id], all_properties)

render_property_context(property_by_id, project_by_id)
render_lead_capture(property_by_id)
render_ask_nova(
    all_properties,
    projects,
    current_property_id=st.session_state.selected_property_id,
    current_project_id=project_id if view == "project" else None,
    compared_property_ids=tuple(st.session_state.compare_ids),
)
render_footer()
render_requested_scroll(SEARCH_RESULTS_TARGET)
