from __future__ import annotations

from components.scroll_navigation import (
    LEAD_FORM_TARGET,
    PROPERTY_DETAILS_TARGET,
    SCROLL_REQUEST_ID_STATE_KEY,
    SCROLL_TARGET_STATE_KEY,
    SEARCH_RESULTS_TARGET,
    consume_scroll_target,
    render_browser_script,
    render_requested_scroll,
)


def test_scroll_target_is_consumed_once() -> None:
    state = {SCROLL_TARGET_STATE_KEY: SEARCH_RESULTS_TARGET}

    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is True
    assert state[SCROLL_TARGET_STATE_KEY] is None
    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is False


def test_unrelated_rerun_does_not_consume_or_replace_scroll_target() -> None:
    state = {SCROLL_TARGET_STATE_KEY: PROPERTY_DETAILS_TARGET}

    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is False
    assert state[SCROLL_TARGET_STATE_KEY] == PROPERTY_DETAILS_TARGET


def test_browser_script_uses_current_streamlit_iframe_api(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        "components.scroll_navigation.st.iframe",
        lambda script, **kwargs: calls.append((script, kwargs)),
    )
    monkeypatch.setattr(
        "components.scroll_navigation.st.components.v1.html",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("deprecated component API should not be used")
        ),
    )

    render_browser_script("<script>window.__qa = true;</script>")

    assert calls == [
        (
            "<script>window.__qa = true;</script>",
            {"height": 1, "tab_index": -1},
        )
    ]


def test_lead_form_scroll_uses_one_request_and_is_consumed(monkeypatch) -> None:
    import components.scroll_navigation as navigation

    state = {
        SCROLL_TARGET_STATE_KEY: LEAD_FORM_TARGET,
        SCROLL_REQUEST_ID_STATE_KEY: 7,
    }
    scripts = []
    monkeypatch.setattr(navigation.st, "session_state", state)
    monkeypatch.setattr(navigation, "render_browser_script", scripts.append)

    assert render_requested_scroll(LEAD_FORM_TARGET) is True
    assert state[SCROLL_TARGET_STATE_KEY] is None
    assert len(scripts) == 1
    assert scripts[0].count("scrollIntoView") == 1
    assert "maxAttempts" not in scripts[0]
    assert "requestKey" in scripts[0]
    assert render_requested_scroll(LEAD_FORM_TARGET) is False
    assert len(scripts) == 1
