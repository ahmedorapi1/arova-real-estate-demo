from __future__ import annotations

import streamlit as st

from components.scroll_navigation import render_browser_script
from src.ask_nova import NovaContext, answer_nova_query
from src.company_knowledge import load_company_knowledge
from src.i18n import (
    format_area_ar,
    format_egp_ar,
    property_type_ar,
    status_ar,
    use_arabic_response,
)
from src.llm import LLMError
from src.models import MatchResult, Project, Property, Requirements
from src.utils import format_egp, get_logger, safe_html


logger = get_logger(__name__)

WELCOME_MESSAGE = (
    "أهلًا، أنا NOVA AI. اسألني عن الوحدات، المشاريع، أنظمة الدفع، "
    "أو أي حاجة تخص NOVA."
)

SUGGESTIONS = (
    ("دورلي على وحدة", "عايز وحدة مناسبة"),
    ("شقق أقل من 3 مليون", "وريني شقق أقل من 3 مليون"),
    ("جاهز للاستلام", "وريني وحدات جاهزة للاستلام"),
    ("أقل مقدم", "عايز أقل مقدم"),
    ("مشاريعنا", "عندكم مشاريع إيه؟"),
    ("عنوان ومواعيد الشركة", "فين مقر الشركة ومواعيد العمل؟"),
    ("سياسة الحجز", "سياسة الحجز إيه؟"),
)


def initialize_nova_state() -> None:
    defaults = {
        "nova_chat_open": False,
        "nova_messages": [],
        "nova_requirements": Requirements(),
        "nova_result_property_ids": [],
        "nova_result_project_ids": [],
        "nova_match_results": [],
        "nova_pending_query": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _open_chat() -> None:
    st.session_state.nova_chat_open = True


def _close_chat() -> None:
    st.session_state.nova_chat_open = False


def _clear_chat() -> None:
    st.session_state.nova_messages = []
    st.session_state.nova_requirements = Requirements()
    st.session_state.nova_result_property_ids = []
    st.session_state.nova_result_project_ids = []
    st.session_state.nova_match_results = []
    st.session_state.nova_pending_query = None


def _queue_query(query: str) -> None:
    st.session_state.nova_pending_query = query


def _open_property(property_id: str) -> None:
    viewed = list(st.session_state.get("viewed_property_ids", []))
    if property_id not in viewed:
        viewed.append(property_id)
    st.session_state.viewed_property_ids = viewed[-12:]
    st.session_state.selected_property_id = property_id
    st.session_state.requirements = st.session_state.get(
        "nova_requirements", Requirements()
    )
    nova_results = st.session_state.get("nova_match_results", [])
    if nova_results:
        st.session_state.match_results = nova_results
    st.session_state.nova_chat_open = False
    st.query_params["view"] = "home"
    if "project" in st.query_params:
        del st.query_params["project"]


def _open_project(project_id: str) -> None:
    st.session_state.selected_project_id = project_id
    st.session_state.nova_chat_open = False
    st.query_params["view"] = "project"
    st.query_params["project"] = project_id


def _compact_property_markup(item: Property, *, arabic: bool) -> str:
    image = item.cover_image_url or "https://placehold.co/800x500/F0ECE6/0F172A?text=Property"
    if arabic:
        type_label = property_type_ar(item.property_type)
        price = format_egp_ar(item.price)
        area = format_area_ar(item.area_m2)
        facts = f"{item.bedrooms} غرف · {area}"
        down = f"المقدم {format_egp_ar(item.down_payment)}"
        status = status_ar(item.status)
    else:
        type_label = item.property_type
        price = format_egp(item.price)
        facts = f"{item.bedrooms} bedrooms · {item.area_m2:g} m²"
        down = f"Down payment {format_egp(item.down_payment)}"
        status = item.status
    return f"""
<article class="nova-property-card" dir="{'rtl' if arabic else 'ltr'}">
  <img src="{safe_html(image)}" alt="{safe_html(item.title)}" loading="lazy">
  <div class="nova-property-copy">
    <div class="nova-property-status">{safe_html(status)}</div>
    <strong>{safe_html(item.title)}</strong>
    <span>{safe_html(item.location)} · {safe_html(type_label)}</span>
    <b>{safe_html(price)}</b>
    <small>{safe_html(facts)} · {safe_html(down)}</small>
  </div>
</article>
"""


def _render_property_results(
    property_ids: list[str],
    property_by_id: dict[str, Property],
    *,
    message_index: int,
    arabic: bool,
) -> None:
    for property_id in property_ids[:3]:
        item = property_by_id.get(property_id)
        if item is None:
            continue
        st.markdown(_compact_property_markup(item, arabic=arabic), unsafe_allow_html=True)
        st.button(
            "عرض الوحدة" if arabic else "View Property",
            key=f"nova_view_property_{message_index}_{item.property_id}",
            on_click=_open_property,
            args=(item.property_id,),
            width="stretch",
        )


def _render_project_results(
    project_ids: list[str],
    project_by_id: dict[str, Project],
    *,
    message_index: int,
    arabic: bool,
) -> None:
    for project_id in project_ids:
        project = project_by_id.get(project_id)
        if project is None:
            continue
        st.markdown(
            f'<div class="nova-project-row"><strong>{safe_html(project.project_name)}</strong>'
            f'<span>{safe_html(project.location)} · {safe_html(project.developer)}</span></div>',
            unsafe_allow_html=True,
        )
        st.button(
            "عرض المشروع" if arabic else "View Project",
            key=f"nova_view_project_{message_index}_{project.project_id}",
            on_click=_open_project,
            args=(project.project_id,),
            width="stretch",
        )


def _submit_query(
    query: str,
    properties: list[Property],
    projects: list[Project],
    *,
    current_property_id: str | None,
    current_project_id: str | None,
    compared_property_ids: tuple[str, ...],
) -> None:
    cleaned = " ".join(query.split())
    if not cleaned:
        return
    messages = list(st.session_state.nova_messages)
    messages.append({"role": "user", "text": cleaned})
    st.session_state.nova_messages = messages[-20:]
    context = NovaContext(
        current_property_id=current_property_id,
        current_project_id=current_project_id,
        compared_property_ids=compared_property_ids,
        result_property_ids=tuple(st.session_state.nova_result_property_ids),
        result_project_ids=tuple(st.session_state.nova_result_project_ids),
        requirements=st.session_state.nova_requirements,
    )
    try:
        answer = answer_nova_query(
            cleaned,
            properties,
            projects,
            load_company_knowledge(),
            context=context,
        )
    except LLMError as exc:
        logger.warning("Ask NOVA requirement extraction failed: %s", exc)
        text = (
            "مش قادر أحدّث بحث الوحدات دلوقتي. جرّب تاني بعد لحظات."
            if use_arabic_response(cleaned)
            else "I couldn't update the property search right now. Please try again shortly."
        )
        response = {"role": "assistant", "text": text, "intent": "error"}
    except Exception:
        logger.exception("Ask NOVA request failed")
        text = (
            "حصلت مشكلة مؤقتة. جرّب تاني، أو تواصل مع مستشار مبيعات من NOVA."
            if use_arabic_response(cleaned)
            else "Something went wrong temporarily. Please try again or contact a NOVA sales advisor."
        )
        response = {"role": "assistant", "text": text, "intent": "error"}
    else:
        if answer.requirements is not None:
            st.session_state.nova_requirements = answer.requirements
        if answer.intent in {
            "property_search",
            "inventory_availability",
            "property_details",
        }:
            st.session_state.nova_result_property_ids = [
                item.property_id for item in answer.properties
            ]
            st.session_state.nova_match_results = list(answer.match_results)
        if answer.intent in {
            "project_list",
            "project_recommendation",
            "project_details",
            "inventory_availability",
        } and answer.projects:
            st.session_state.nova_result_project_ids = [
                item.project_id for item in answer.projects
            ]
        response = {
            "role": "assistant",
            "text": answer.text,
            "intent": answer.intent,
            "property_ids": [item.property_id for item in answer.properties],
            "project_ids": [item.project_id for item in answer.projects],
            "arabic": use_arabic_response(cleaned),
        }
    messages = list(st.session_state.nova_messages)
    messages.append(response)
    st.session_state.nova_messages = messages[-20:]


_AUTO_SCROLL_JS = """
(function() {
  const scrollToLatest = () => {
    try {
      const panel = window.parent.document.querySelector('.st-key-ask_nova_panel');
      if (panel) {
        panel.scrollTo({ top: panel.scrollHeight, behavior: 'auto' });
      }
    } catch (_error) {
      // The chat remains usable if a browser blocks parent-frame scrolling.
    }
  };
  window.requestAnimationFrame(scrollToLatest);
  window.setTimeout(scrollToLatest, 250);
  window.setTimeout(scrollToLatest, 800);
})();
"""


def _render_auto_scroll(message_count: int) -> None:
    if message_count:
        render_browser_script(f"<script>{_AUTO_SCROLL_JS}</script>")


def render_ask_nova(
    properties: list[Property],
    projects: list[Project],
    *,
    current_property_id: str | None = None,
    current_project_id: str | None = None,
    compared_property_ids: tuple[str, ...] = (),
) -> None:
    initialize_nova_state()
    if not st.session_state.nova_chat_open:
        with st.container(key="ask_nova_launcher"):
            st.button(
                "اسأل NOVA AI",
                key="open_ask_nova",
                icon=":material/auto_awesome:",
                on_click=_open_chat,
                help="افتح مستشارك العقاري الذكي",
            )
        return

    property_by_id = {item.property_id: item for item in properties}
    project_by_id = {item.project_id: item for item in projects}
    with st.container(key="ask_nova_panel"):
        st.markdown(
            """
<div class="nova-chat-header">
  <div class="nova-ai-mark">✦</div>
  <div><strong>NOVA AI</strong><span>مستشارك العقاري الذكي</span></div>
</div>
""",
            unsafe_allow_html=True,
        )
        header_actions = st.columns(2, gap="small")
        header_actions[0].button(
            "مسح المحادثة",
            key="clear_ask_nova",
            on_click=_clear_chat,
            width="stretch",
            help="امسح المحادثة وسياق البحث الحالي",
        )
        header_actions[1].button(
            "إغلاق",
            key="close_ask_nova",
            on_click=_close_chat,
            width="stretch",
        )

        pending_query = st.session_state.pop("nova_pending_query", None)
        if pending_query:
            with st.spinner("NOVA بيراجع أحدث البيانات المتاحة..."):
                _submit_query(
                    pending_query,
                    properties,
                    projects,
                    current_property_id=current_property_id,
                    current_project_id=current_project_id,
                    compared_property_ids=compared_property_ids,
                )

        messages = list(st.session_state.nova_messages)
        if not messages:
            with st.chat_message("assistant", avatar=":material/auto_awesome:"):
                st.markdown(WELCOME_MESSAGE)
            suggestion_columns = st.columns(2, gap="small")
            for index, (label, prompt) in enumerate(SUGGESTIONS):
                suggestion_columns[index % 2].button(
                    label,
                    key=f"nova_suggestion_{index}",
                    on_click=_queue_query,
                    args=(prompt,),
                    width="stretch",
                )
        else:
            for index, message in enumerate(messages):
                role = str(message.get("role", "assistant"))
                with st.chat_message(
                    "user" if role == "user" else "assistant",
                    avatar="👤" if role == "user" else ":material/auto_awesome:",
                ):
                    st.markdown(str(message.get("text", "")))
                    if role == "assistant":
                        arabic = bool(message.get("arabic", False))
                        _render_property_results(
                            list(message.get("property_ids", [])),
                            property_by_id,
                            message_index=index,
                            arabic=arabic,
                        )
                        _render_project_results(
                            list(message.get("project_ids", [])),
                            project_by_id,
                            message_index=index,
                            arabic=arabic,
                        )

        query = st.chat_input("اكتب سؤالك لـ NOVA AI...", key="nova_chat_input")
        if query:
            with st.spinner("NOVA بيراجع أحدث البيانات المتاحة..."):
                _submit_query(
                    query,
                    properties,
                    projects,
                    current_property_id=current_property_id,
                    current_project_id=current_project_id,
                    compared_property_ids=compared_property_ids,
                )
            st.rerun()
        _render_auto_scroll(len(st.session_state.nova_messages))
