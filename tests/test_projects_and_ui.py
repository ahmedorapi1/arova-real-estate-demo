from __future__ import annotations

import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.config import get_config
from src.knowledge import (
    answer_project_inventory_question,
    is_project_inventory_question,
    project_inventory_matches,
)
from src.models import Requirements
from src.refinement import build_pending_follow_up
from components.scroll_navigation import (
    LEAD_FORM_SCROLL_PENDING_STATE_KEY,
    LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY,
    PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY,
    PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY,
    SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY,
    SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY,
)


def _app_test(monkeypatch, *, view: str = "home") -> AppTest:
    monkeypatch.setenv("DATA_MODE", "demo")
    get_config.cache_clear()
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    app = AppTest.from_file(app_path)
    if view != "home":
        app.query_params = {"view": view}
    return app.run(timeout=20)


def _seed_location_follow_up(app: AppTest) -> AppTest:
    requirements = Requirements(
        property_type="Apartment",
        bedrooms=3,
        area_min=150,
        budget_max=3_500_000,
        down_payment_max=500_000,
        installment_max=25_000,
    )
    app.session_state["requirements"] = requirements
    app.session_state["match_results"] = []
    app.session_state["has_searched"] = True
    app.session_state["pending_follow_up"] = build_pending_follow_up(requirements)
    return app.run(timeout=20)


def test_property_details_renders_interest_cta(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    assert not app.exception
    details = next(button for button in app.button if str(button.key).startswith("featured_detail_"))
    property_id = str(details.key).removeprefix("featured_detail_")
    app = details.click().run(timeout=20)
    assert not app.exception
    assert app.session_state["selected_property_id"] == property_id
    assert app.session_state[PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert any('id="selected-property-details"' in item.value for item in app.markdown)
    assert any(
        button.label == "مهتم بالوحدة" and str(button.key).startswith("detail_interest_")
        for button in app.button
    )


def test_interest_action_opens_anonymous_lead_form(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    assert not any(item.label == "الاسم" for item in app.text_input)
    interest = next(button for button in app.button if str(button.key).startswith("featured_interest_"))
    property_id = str(interest.key).removeprefix("featured_interest_")
    app = interest.click().run(timeout=20)
    assert not app.exception
    assert app.session_state["interested_property_id"] == property_id
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert app.session_state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert app.session_state[PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY] == 0
    labels = {item.label for item in app.text_input}
    assert {"الاسم", "رقم الموبايل"}.issubset(labels)
    assert any(button.label == "إرسال الطلب" for button in app.button)

    app = app.run(timeout=20)
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert app.session_state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False

    later_interest = next(
        button
        for button in app.button
        if str(button.key).startswith("featured_interest_")
        and str(button.key).removeprefix("featured_interest_") != property_id
    )
    later_property_id = str(later_interest.key).removeprefix("featured_interest_")
    app = later_interest.click().run(timeout=20)
    assert app.session_state["interested_property_id"] == later_property_id
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 2
    assert app.session_state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is False


def test_projects_navigation_opens_project_details(monkeypatch) -> None:
    app = _app_test(monkeypatch, view="projects")
    assert not app.exception
    project_buttons = [button for button in app.button if button.label == "عرض المشروع"]
    assert len(project_buttons) == 3
    app = project_buttons[0].click().run(timeout=20)
    assert not app.exception
    assert dict(app.query_params)["view"] == ["project"]
    assert any(header.value == "Serein Residences" for header in app.header)
    assert any(button.label == "اسأل عن المشروع" for button in app.button)
    assert any(button.label == "مهتم بالوحدة" for button in app.button)


def test_dedicated_follow_up_input_updates_existing_search(monkeypatch) -> None:
    app = _seed_location_follow_up(_app_test(monkeypatch))
    follow_up = next(item for item in app.text_input if "أنهي منطقة أو مدينة" in item.label)
    follow_up.set_value("New Damietta")
    update = next(button for button in app.button if button.label == "تحديث الترشيحات")
    app = update.click().run(timeout=20)
    assert not app.exception
    requirements = app.session_state["requirements"]
    assert requirements.location == "New Damietta"
    assert requirements.bedrooms == 3
    assert requirements.budget_max == 3_500_000


def test_main_chat_answers_the_pending_location_question(monkeypatch) -> None:
    app = _seed_location_follow_up(_app_test(monkeypatch))
    assert len(app.chat_input) == 1
    app = app.chat_input[0].set_value("New Damietta").run(timeout=20)
    assert not app.exception
    requirements = app.session_state["requirements"]
    assert requirements.location == "New Damietta"
    assert requirements.area_min == 150
    assert requirements.installment_max == 25_000


def test_new_main_search_clears_prior_budget_and_conversation(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: json.dumps(
            {
                "property_type": "Apartment",
                "location": None,
                "budget_max": 800_000,
                "down_payment_max": None,
                "installment_max": None,
                "bedrooms": 3,
                "area_min": None,
                "purpose": None,
                "finishing": None,
                "delivery_preference": None,
                "other_preferences": [],
            }
        ),
    )
    app = _app_test(monkeypatch)
    app.session_state["requirements"] = Requirements(
        property_type="Apartment",
        bedrooms=2,
        budget_max=3_500_000,
    )
    app.session_state["conversation"] = [
        {"role": "customer", "text": "ميزانيتي 3.5 مليون"},
        {"role": "consultant", "text": "Previous recommendations"},
    ]
    app = app.run(timeout=20)

    query = next(item for item in app.text_area if item.label == "طلب الوحدة")
    query.set_value("عايز شقة 3 غرف")
    submit = next(button for button in app.button if button.label == "اعرض أنسب الوحدات")
    app = submit.click().run(timeout=20)

    assert not app.exception
    requirements = app.session_state["requirements"]
    assert requirements.bedrooms == 3
    assert requirements.budget_max is None
    customer_messages = [
        item["text"]
        for item in app.session_state["conversation"]
        if item["role"] == "customer"
    ]
    assert customer_messages == ["عايز شقة 3 غرف"]


def test_project_inventory_questions_use_available_structured_units(projects, properties) -> None:
    project = next(item for item in projects if item.project_id == "PRJ001")
    question = "Do you have a 3-bedroom apartment in this project?"
    assert is_project_inventory_question(question)
    matches = project_inventory_matches(question, project, properties)
    assert matches
    assert all(item.project_id == project.project_id for item in matches)
    assert all(item.status == "Available" for item in matches)
    assert all(item.property_type == "Apartment" and item.bedrooms == 3 for item in matches)
    answer, answer_matches = answer_project_inventory_question(question, project, properties)
    assert answer_matches == matches
    assert all(item.property_id in answer for item in matches[:3])


def test_available_amenities_question_stays_on_project_knowledge_path() -> None:
    assert not is_project_inventory_question("What amenities are available?")
    assert not is_project_inventory_question("When is delivery?")
    assert is_project_inventory_question("What units are available here?")


def test_interest_cta_css_covers_normal_hover_focus_active_and_disabled() -> None:
    theme = (Path(__file__).resolve().parent.parent / "components" / "theme.py").read_text(
        encoding="utf-8"
    )
    assert 'button[data-testid="stBaseButton-primary"]' in theme
    assert ":hover" in theme
    assert ":focus" in theme
    assert ":active" in theme
    assert ":disabled" in theme
    assert "background:#fff !important; color:var(--navy) !important" in theme


def test_ask_nova_launcher_opens_welcome_state(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    launcher = next(button for button in app.button if button.label == "اسأل NOVA AI")
    app = launcher.click().run(timeout=20)
    assert not app.exception
    markup = "\n".join(item.value for item in app.markdown)
    assert "NOVA AI" in markup
    assert "مستشارك العقاري الذكي" in markup
    assert any("أهلًا، أنا NOVA AI" in item.value for item in app.markdown)
    assert any(button.label == "شقق أقل من 3 مليون" for button in app.button)
    assert any(
        item.key == "nova_chat_input" and item.placeholder == "اكتب سؤالك لـ NOVA AI..."
        for item in app.chat_input
    )


def test_ask_nova_company_suggestion_runs_as_a_chat_query(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    launcher = next(button for button in app.button if button.label == "اسأل NOVA AI")
    app = launcher.click().run(timeout=20)
    suggestion = next(
        button for button in app.button if button.label == "عنوان ومواعيد الشركة"
    )
    app = suggestion.click().run(timeout=20)
    assert not app.exception
    assert any(
        "دمياط الجديدة" in item.value
        for item in app.markdown
    )
