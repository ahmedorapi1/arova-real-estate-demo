from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.config import get_config
from src.llm import LLMUnavailableError
from src.matching import available_properties, search_properties
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Requirements
from src.quick_filters import (
    requirements_from_quick_filters,
    toggle_quick_filter_id,
)
from components.scroll_navigation import (
    LEAD_FORM_SCROLL_PENDING_STATE_KEY,
    LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY,
    PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY,
    PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY,
    SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY,
    SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY,
)


APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _app_test(monkeypatch, *, view: str = "home") -> AppTest:
    monkeypatch.setenv("DATA_MODE", "demo")
    get_config.cache_clear()
    app = AppTest.from_file(APP_PATH)
    if view != "home":
        app.query_params = {"view": view}
    return app.run(timeout=20)


def _button(app: AppTest, key: str):
    return next(button for button in app.button if str(button.key) == key)


def test_toggle_supports_multiple_filters_and_deselection() -> None:
    selected = toggle_quick_filter_id([], "apartment_under_3m")
    assert selected == ["apartment_under_3m"]
    selected = toggle_quick_filter_id(selected, "three_bedrooms")
    assert selected == ["apartment_under_3m", "three_bedrooms"]
    selected = toggle_quick_filter_id(selected, "apartment_under_3m")
    assert selected == ["three_bedrooms"]


def test_combined_quick_filters_map_to_one_requirements_object() -> None:
    requirements = requirements_from_quick_filters(
        ["apartment_under_3m", "three_bedrooms", "ready_to_move"]
    )
    assert requirements.property_type == "Apartment"
    assert requirements.budget_max == 3_000_000
    assert requirements.bedrooms == 3
    assert requirements.delivery_preference == "Ready to Move"


def test_lowest_down_payment_filter_is_qualitative() -> None:
    requirements = requirements_from_quick_filters(["lowest_down_payment"])
    assert requirements.down_payment_max is None
    assert requirements.budget_max is None
    assert LOWEST_DOWN_PAYMENT_PREFERENCE in requirements.other_preferences


def test_lowest_down_payment_preference_uses_candidate_payment_scoring(properties) -> None:
    base = next(item for item in properties if item.property_id == "P006")
    higher = replace(base, property_id="HIGH", down_payment=700_000)
    lower = replace(base, property_id="LOW", down_payment=300_000)
    requirements = Requirements(
        property_type=base.property_type,
        location=base.location,
        bedrooms=base.bedrooms,
        other_preferences=(LOWEST_DOWN_PAYMENT_PREFERENCE,),
    )
    results, _ = search_properties([higher, lower], requirements)
    assert results[0].property.property_id == "LOW"
    assert requirements.down_payment_max is None


def test_selecting_filter_does_not_execute_search(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app = _button(app, "quick_filter_apartment_under_3m").click().run(timeout=20)
    assert not app.exception
    assert app.session_state["quick_filter_ids"] == ["apartment_under_3m"]
    assert app.session_state["has_searched"] is False
    assert app.session_state["match_results"] == []
    assert app.session_state[SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert app.session_state[PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY] == 0


def test_first_quick_filter_search_scrolls_only_to_results(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app = _button(app, "quick_filter_apartment_under_3m").click().run(timeout=20)

    app.session_state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] = True
    app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] = 4
    app = _button(app, "run_combined_property_search").click().run(timeout=20)

    assert not app.exception
    assert app.session_state["has_searched"] is True
    assert app.session_state[SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert app.session_state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 4
    assert app.session_state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert app.session_state[PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY] is False
    assert any('id="nova-search-results"' in item.value for item in app.markdown)
    assert not any('id="interest"' in item.value for item in app.markdown)


def test_multiple_filters_stay_selected_and_clicking_again_removes_one(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app = _button(app, "quick_filter_apartment_under_3m").click().run(timeout=20)
    app = _button(app, "quick_filter_three_bedrooms").click().run(timeout=20)
    assert app.session_state["quick_filter_ids"] == [
        "apartment_under_3m",
        "three_bedrooms",
    ]
    assert app.session_state["has_searched"] is False
    app = _button(app, "quick_filter_apartment_under_3m").click().run(timeout=20)
    assert app.session_state["quick_filter_ids"] == ["three_bedrooms"]


def test_show_best_matches_combines_filters_without_stale_state(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app.session_state["requirements"] = Requirements(
        property_type="Villa",
        location="Sheikh Zayed",
        budget_max=9_000_000,
        down_payment_max=1_000_000,
        installment_max=50_000,
        bedrooms=4,
        finishing="Fully Finished",
        delivery_preference="2029",
    )
    app = app.run(timeout=20)
    app = _button(app, "quick_filter_apartment_under_3m").click().run(timeout=20)
    app = _button(app, "quick_filter_three_bedrooms").click().run(timeout=20)
    app = _button(app, "run_combined_property_search").click().run(timeout=20)
    assert not app.exception
    requirements = app.session_state["requirements"]
    assert requirements.property_type == "Apartment"
    assert requirements.budget_max == 3_000_000
    assert requirements.bedrooms == 3
    assert requirements.location is None
    assert requirements.down_payment_max is None
    assert requirements.installment_max is None
    assert requirements.finishing is None
    assert requirements.delivery_preference is None


def test_lowest_down_payment_ui_search_never_creates_numeric_limit(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app = _button(app, "quick_filter_lowest_down_payment").click().run(timeout=20)
    app = _button(app, "run_combined_property_search").click().run(timeout=20)
    requirements = app.session_state["requirements"]
    assert requirements.down_payment_max is None
    assert LOWEST_DOWN_PAYMENT_PREFERENCE in requirements.other_preferences
    assert app.session_state["match_results"]


def test_manual_query_and_quick_filters_merge_without_weakening_grounding(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: json.dumps(
            {
                "property_type": None,
                "location": "New Damietta",
                "budget_max": None,
                "down_payment_max": None,
                "installment_max": None,
                "bedrooms": None,
                "area_min": None,
                "purpose": None,
                "finishing": None,
                "delivery_preference": None,
                "other_preferences": [],
            }
        ),
    )
    app = _app_test(monkeypatch)
    query = next(item for item in app.text_area if item.label == "طلب الوحدة")
    query.set_value("عايز حاجة في New Damietta")
    app = _button(app, "quick_filter_three_bedrooms").click().run(timeout=20)
    app = _button(app, "quick_filter_ready_to_move").click().run(timeout=20)
    app = _button(app, "run_combined_property_search").click().run(timeout=20)
    requirements = app.session_state["requirements"]
    assert requirements.location == "New Damietta"
    assert requirements.bedrooms == 3
    assert requirements.delivery_preference == "Ready to Move"
    assert requirements.budget_max is None
    assert requirements.down_payment_max is None


def test_homepage_exact_query_survives_llm_runtime_failure(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise LLMUnavailableError("Ollama returned HTTP 500 while loading the model.")

    monkeypatch.setattr("src.llm.generate_answer", unavailable)
    app = _app_test(monkeypatch)
    query = next(item for item in app.text_area if item.label == "طلب الوحدة")
    query.set_value("شقة أقل من 3 مليون")
    app = _button(app, "run_combined_property_search").click().run(timeout=20)

    assert not app.exception
    assert not app.error
    requirements = app.session_state["requirements"]
    assert requirements.property_type == "Apartment"
    assert requirements.budget_max == 3_000_000
    assert app.session_state["has_searched"] is True
    assert app.session_state["match_results"]
    assert app.session_state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is False
    assert app.session_state[SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert app.session_state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert any('id="nova-search-results"' in item.value for item in app.markdown)


def test_homepage_preserves_egyptian_arabic_max_down_payment(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise LLMUnavailableError("Provider unavailable during deterministic fallback test.")

    monkeypatch.setattr("src.llm.generate_answer", unavailable)
    app = _app_test(monkeypatch)
    query = next(item for item in app.text_area if item.label == "طلب الوحدة")
    query.set_value(
        "عايز شقة في دمياط الجديدة، 3 غرف، "
        "أقل من 3 مليون، والمقدم مايزدش عن 500 ألف، "
        "وتكون جاهزة للاستلام"
    )
    app = _button(app, "run_combined_property_search").click().run(timeout=20)

    assert not app.exception
    assert not app.error
    requirements = app.session_state["requirements"]
    assert requirements.property_type == "Apartment"
    assert requirements.location == "New Damietta"
    assert requirements.bedrooms == 3
    assert requirements.budget_max == 3_000_000
    assert requirements.down_payment_max == 500_000
    assert requirements.delivery_preference == "Ready to Move"


def test_clear_filters_resets_only_quick_selection(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app.session_state["requirements"] = Requirements(location="New Damietta")
    app = app.run(timeout=20)
    app = _button(app, "quick_filter_three_bedrooms").click().run(timeout=20)
    app = _button(app, "clear_quick_filters").click().run(timeout=20)
    assert app.session_state["quick_filter_ids"] == []
    assert app.session_state["requirements"].location == "New Damietta"


def test_homepage_has_at_most_three_featured_cards(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    featured_details = [
        button
        for button in app.button
        if str(button.key).startswith("featured_detail_")
    ]
    assert 0 < len(featured_details) <= 3


def test_view_all_opens_same_available_inventory_with_load_more(
    monkeypatch,
    properties,
) -> None:
    app = _app_test(monkeypatch)
    app = _button(app, "view_all_properties").click().run(timeout=20)
    assert not app.exception
    assert dict(app.query_params)["view"] == ["properties"]
    first_page_ids = {
        str(button.key).removeprefix("all_properties_detail_")
        for button in app.button
        if str(button.key).startswith("all_properties_detail_")
    }
    central_available = available_properties(properties)
    assert first_page_ids == {item.property_id for item in central_available[:12]}
    if len(central_available) > 12:
        app = _button(app, "load_more_properties").click().run(timeout=20)
        visible_ids = {
            str(button.key).removeprefix("all_properties_detail_")
            for button in app.button
            if str(button.key).startswith("all_properties_detail_")
        }
        assert visible_ids == {item.property_id for item in central_available[:24]}
