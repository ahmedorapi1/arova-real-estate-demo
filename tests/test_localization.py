from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.config import get_config
from src.i18n import project_text_ar, t, translate_relaxation, use_arabic_response
from src.knowledge import answer_project_question
from src.llm import heuristic_extract
from src.refinement import FOLLOW_UP_PROMPTS


APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _app_test(monkeypatch) -> AppTest:
    monkeypatch.setenv("DATA_MODE", "demo")
    get_config.cache_clear()
    return AppTest.from_file(APP_PATH).run(timeout=20)


def _markup(app: AppTest) -> str:
    return "\n".join(item.value for item in app.markdown)


def test_home_is_arabic_first_and_has_rtl_marker(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    assert not app.exception
    markup = _markup(app)
    assert t("nav.home") in markup
    assert t("nav.projects") in markup
    assert t("nav.saved") in markup
    assert "AROVA Developments" in markup
    assert 'src="data:image/png;base64,' in markup
    assert '<span class="hero-line hero-line-primary">قولنا بتدور على إيه..</span>' in markup
    assert '<span class="hero-line hero-line-accent">وإحنا نرشحلك الأنسب</span>' in markup
    assert 'class="aqarflow-rtl-marker"' in markup
    assert 'dir="rtl"' in markup


def test_property_cards_and_lead_form_use_arabic_labels(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    markup = _markup(app)
    assert t("card.down_payment") in markup
    assert t("card.installment") in markup
    assert any(button.label == t("card.view_details") for button in app.button)
    interest = next(
        button for button in app.button if str(button.key).startswith("featured_interest_")
    )
    app = interest.click().run(timeout=20)
    labels = {item.label for item in app.text_input}
    assert {t("lead.name"), t("lead.phone")}.issubset(labels)
    assert any(button.label == t("lead.submit") for button in app.button)


def test_saved_and_comparison_views_use_arabic_labels(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    app.session_state["saved_property_ids"] = ["P001", "P002"]
    app.session_state["saved_storage_loaded"] = True
    app.session_state["saved_storage_dirty"] = False
    app.session_state["compare_ids"] = ["P001", "P002"]
    app.query_params = {"view": "saved"}
    app = app.run(timeout=20)
    assert not app.exception
    markup = _markup(app)
    assert t("saved.title") in markup
    assert any(header.value == t("compare.title") for header in app.header)
    assert t("compare.price") in markup
    assert t("compare.delivery") in markup


def test_follow_up_and_response_language_are_natural_arabic() -> None:
    assert FOLLOW_UP_PROMPTS["location"].question_ar == "تحب تكون الوحدة في أنهي منطقة أو مدينة؟"
    assert FOLLOW_UP_PROMPTS["down_payment_max"].question_ar == "أقصى مقدم مناسب ليك كام؟"
    assert use_arabic_response("عايز apartment 3 bedrooms في حدود 4 مليون")
    assert not use_arabic_response("I need a three-bedroom apartment")
    assert "أعلى من الميزانية" in translate_relaxation("Above your stated budget")


def test_mixed_input_keeps_existing_structured_extraction() -> None:
    requirements = heuristic_extract(
        "عايز apartment 3 bedrooms في حدود 4 مليون ومقدم 600k في New Damietta",
        ["New Damietta", "New Cairo"],
    )
    assert requirements.property_type == "Apartment"
    assert requirements.bedrooms == 3
    assert requirements.budget_max == 4_000_000
    assert requirements.down_payment_max == 600_000
    assert requirements.location == "New Damietta"


def test_project_customer_answer_can_be_egyptian_arabic(projects) -> None:
    answer = answer_project_question("المشروع فيه إيه خدمات؟", projects[0], arabic=True)
    assert answer.startswith("الخدمات المسجلة في")
    assert projects[0].project_name in answer
    assert project_text_ar(projects[0].amenities[0]) in answer
