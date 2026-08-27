from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

import components.saved_properties as saved_page
from src.config import get_config
from src.saved_properties import (
    normalize_saved_ids,
    resolve_saved_properties,
    toggle_saved_id,
)


APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _app_test(monkeypatch, *, view: str = "home") -> AppTest:
    monkeypatch.setenv("DATA_MODE", "demo")
    get_config.cache_clear()
    app = AppTest.from_file(APP_PATH)
    if view != "home":
        app.query_params = {"view": view}
    return app.run(timeout=20)


def _seed_saved(app: AppTest, saved_ids: list[str], *, view: str = "saved") -> AppTest:
    app.session_state["saved_property_ids"] = saved_ids
    app.session_state["saved_storage_loaded"] = True
    app.session_state["saved_storage_dirty"] = False
    app.query_params = {"view": view}
    return app.run(timeout=20)


def test_save_property_updates_ids_without_opening_lead(monkeypatch) -> None:
    app = _app_test(monkeypatch)
    save = next(button for button in app.button if button.key == "featured_save_P001")
    app = save.click().run(timeout=20)
    assert not app.exception
    assert app.session_state["saved_property_ids"] == ["P001"]
    assert app.session_state["interested_property_id"] is None
    assert not any(item.label == "الاسم" for item in app.text_input)


def test_unsave_property_removes_id(monkeypatch) -> None:
    app = _seed_saved(_app_test(monkeypatch), ["P001"], view="home")
    unsave = next(button for button in app.button if button.key == "featured_save_P001")
    assert unsave.label == "محفوظة"
    app = unsave.click().run(timeout=20)
    assert not app.exception
    assert app.session_state["saved_property_ids"] == []


def test_duplicate_prevention_and_multiple_saved_ids() -> None:
    assert normalize_saved_ids(["P001", "P001", "P014", "P028", "P014"]) == [
        "P001",
        "P014",
        "P028",
    ]
    saved = toggle_saved_id([], "P001")
    saved = toggle_saved_id(saved, "P014")
    assert saved == ["P001", "P014"]


def test_saved_page_renders_current_property_cards_and_count(monkeypatch) -> None:
    monkeypatch.setattr(saved_page, "_build_saved_pdf", lambda *_args: b"%PDF-1.4\n%%EOF")
    app = _seed_saved(_app_test(monkeypatch), ["P001", "P006"])
    assert not app.exception
    assert any(button.key == "saved_detail_P001" for button in app.button)
    assert any(button.key == "saved_detail_P006" for button in app.button)
    assert any("المحفوظات (2)" in item.value for item in app.markdown)
    assert sum(button.label == "إزالة من المحفوظات" for button in app.button) == 2
    downloads = app.get("download_button")
    assert len(downloads) == 1
    assert downloads[0].label == "تحميل الوحدات المحفوظة PDF"
    assert downloads[0].key == "saved_properties_pdf_download"


def test_missing_property_ids_are_removed_safely(monkeypatch) -> None:
    app = _seed_saved(_app_test(monkeypatch), ["P001", "DOES-NOT-EXIST"])
    assert not app.exception
    assert app.session_state["saved_property_ids"] == ["P001"]
    assert not any("DOES-NOT-EXIST" in str(button.key) for button in app.button)


def test_unavailable_saved_property_shows_current_status(monkeypatch, properties) -> None:
    monkeypatch.setattr(saved_page, "_build_saved_pdf", lambda *_args: b"%PDF-1.4\n%%EOF")
    sold = next(item for item in properties if item.status == "Sold")
    app = _seed_saved(_app_test(monkeypatch), [sold.property_id])
    assert not app.exception
    card_markup = "\n".join(item.value for item in app.markdown)
    assert sold.title in card_markup
    assert "✦ مباعة" in card_markup
    assert "status-alert" in card_markup


def test_compare_from_saved_reuses_existing_comparison(monkeypatch) -> None:
    monkeypatch.setattr(saved_page, "_build_saved_pdf", lambda *_args: b"%PDF-1.4\n%%EOF")
    app = _seed_saved(_app_test(monkeypatch), ["P001"])
    compare = next(button for button in app.button if button.key == "saved_compare_P001")
    app = compare.click().run(timeout=20)
    assert not app.exception
    assert app.session_state["compare_ids"] == ["P001"]
    assert any(header.value == "مقارنة الوحدات" for header in app.header)


def test_empty_saved_page_has_no_export_action(monkeypatch) -> None:
    app = _app_test(monkeypatch, view="saved")
    assert not app.exception
    assert app.get("download_button") == []


def test_rendering_export_does_not_create_a_lead(monkeypatch) -> None:
    monkeypatch.setattr(saved_page, "_build_saved_pdf", lambda *_args: b"%PDF-1.4\n%%EOF")
    app = _seed_saved(_app_test(monkeypatch), ["P001"])
    assert not app.exception
    assert app.session_state["interested_property_id"] is None
    assert not any(item.label == "الاسم" for item in app.text_input)


def test_resolver_keeps_unavailable_properties_and_reports_missing(properties) -> None:
    sold = next(item for item in properties if item.status == "Sold")
    resolved, missing = resolve_saved_properties(
        [sold.property_id, "UNKNOWN"],
        properties,
    )
    assert [item.property_id for item in resolved] == [sold.property_id]
    assert resolved[0].status == "Sold"
    assert missing == ["UNKNOWN"]
