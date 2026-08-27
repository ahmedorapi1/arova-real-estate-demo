from __future__ import annotations

from components.scroll_navigation import (
    LEAD_FORM_TARGET,
    LEAD_FORM_SCROLL_PENDING_STATE_KEY,
    LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY,
    PROPERTY_DETAILS_TARGET,
    PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY,
    PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY,
    SEARCH_RESULTS_TARGET,
    SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY,
    SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY,
    cancel_scroll,
    consume_scroll_target,
    request_scroll,
    render_browser_script,
    render_requested_scroll,
    scroll_state_defaults,
)


def test_scroll_target_is_consumed_once() -> None:
    state = scroll_state_defaults()
    state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] = True

    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is True
    assert state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is False
    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is False


def test_unrelated_rerun_does_not_consume_or_replace_scroll_target() -> None:
    state = scroll_state_defaults()
    state[PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY] = True

    assert consume_scroll_target(state, SEARCH_RESULTS_TARGET) is False
    assert state[PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY] is True


def test_request_tokens_are_isolated_by_scroll_target(monkeypatch) -> None:
    import components.scroll_navigation as navigation

    state = scroll_state_defaults()
    monkeypatch.setattr(navigation.st, "session_state", state)

    request_scroll(SEARCH_RESULTS_TARGET)
    request_scroll(LEAD_FORM_TARGET)

    assert state[SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is True
    assert state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is True
    assert state[PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY] == 0
    assert state[PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY] is False

    cancel_scroll(LEAD_FORM_TARGET)
    assert state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False
    assert state[LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY] == 1
    assert state[SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY] is True


def test_browser_script_uses_unframed_trusted_streamlit_html(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        "components.scroll_navigation.st.html",
        lambda script, **kwargs: calls.append((script, kwargs)),
    )
    monkeypatch.setattr(
        "components.scroll_navigation.st.iframe",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("iframe script cannot control the parent app DOM reliably")
        ),
    )

    render_browser_script("<script>window.__qa = true;</script>")

    assert calls == [
        (
            "<script>window.__qa = true;</script>",
            {"unsafe_allow_javascript": True},
        )
    ]


def test_lead_form_scroll_uses_one_request_and_is_consumed(monkeypatch) -> None:
    import components.scroll_navigation as navigation

    state = {
        **scroll_state_defaults(),
        LEAD_FORM_SCROLL_PENDING_STATE_KEY: True,
        LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY: 7,
    }
    scripts = []
    monkeypatch.setattr(navigation.st, "session_state", state)
    monkeypatch.setattr(navigation, "render_browser_script", scripts.append)

    assert render_requested_scroll(LEAD_FORM_TARGET) is True
    assert state[LEAD_FORM_SCROLL_PENDING_STATE_KEY] is False
    assert len(scripts) == 1
    assert scripts[0].count("scrollParent.scrollTop =") == 1
    assert "maxAttempts" not in scripts[0]
    assert "requestKey" in scripts[0]
    assert "data-aqarflow-handled-" in scripts[0]
    assert "window.setTimeout(scrollToTarget, 100)" in scripts[0]
    assert 'dispatchEvent(new Event("scroll"' in scripts[0]
    assert render_requested_scroll(LEAD_FORM_TARGET) is False
    assert len(scripts) == 1


def test_results_scroll_runs_once_after_completed_page_render(monkeypatch) -> None:
    import components.scroll_navigation as navigation

    state = {
        **scroll_state_defaults(),
        SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY: True,
        SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY: 3,
    }
    scripts = []
    monkeypatch.setattr(navigation.st, "session_state", state)
    monkeypatch.setattr(navigation, "render_browser_script", scripts.append)

    assert render_requested_scroll(SEARCH_RESULTS_TARGET) is True
    assert len(scripts) == 1
    assert scripts[0].count("scrollParent.scrollTop =") == 1
    assert "MutationObserver" not in scripts[0]
    assert "setInterval" not in scripts[0]
    assert "window.setTimeout(scrollToTarget, 500)" in scripts[0]
