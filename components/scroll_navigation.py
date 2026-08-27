from __future__ import annotations

import json
from collections.abc import MutableMapping
from typing import Any

import streamlit as st


SEARCH_RESULTS_TARGET = "results"
PROPERTY_DETAILS_TARGET = "details"
LEAD_FORM_TARGET = "interest"

SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY = "search_results_scroll_pending"
SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY = "search_results_scroll_request_id"
PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY = "property_details_scroll_pending"
PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY = "property_details_scroll_request_id"
LEAD_FORM_SCROLL_PENDING_STATE_KEY = "lead_form_scroll_pending"
LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY = "lead_form_scroll_request_id"

ANCHOR_IDS = {
    SEARCH_RESULTS_TARGET: "nova-search-results",
    PROPERTY_DETAILS_TARGET: "selected-property-details",
    LEAD_FORM_TARGET: "interest",
}

SCROLL_PENDING_STATE_KEYS = {
    SEARCH_RESULTS_TARGET: SEARCH_RESULTS_SCROLL_PENDING_STATE_KEY,
    PROPERTY_DETAILS_TARGET: PROPERTY_DETAILS_SCROLL_PENDING_STATE_KEY,
    LEAD_FORM_TARGET: LEAD_FORM_SCROLL_PENDING_STATE_KEY,
}

SCROLL_REQUEST_ID_STATE_KEYS = {
    SEARCH_RESULTS_TARGET: SEARCH_RESULTS_SCROLL_REQUEST_ID_STATE_KEY,
    PROPERTY_DETAILS_TARGET: PROPERTY_DETAILS_SCROLL_REQUEST_ID_STATE_KEY,
    LEAD_FORM_TARGET: LEAD_FORM_SCROLL_REQUEST_ID_STATE_KEY,
}

SCROLL_DELAYS_MS = {
    SEARCH_RESULTS_TARGET: 500,
    PROPERTY_DETAILS_TARGET: 100,
    LEAD_FORM_TARGET: 100,
}


def scroll_state_defaults() -> dict[str, bool | int]:
    defaults: dict[str, bool | int] = {}
    for target in ANCHOR_IDS:
        defaults[SCROLL_PENDING_STATE_KEYS[target]] = False
        defaults[SCROLL_REQUEST_ID_STATE_KEYS[target]] = 0
    return defaults


def request_scroll(target: str) -> None:
    """Queue one supported scroll target for the next completed render."""
    if target not in ANCHOR_IDS:
        raise ValueError(f"Unsupported scroll target: {target}")
    pending_key = SCROLL_PENDING_STATE_KEYS[target]
    request_id_key = SCROLL_REQUEST_ID_STATE_KEYS[target]
    st.session_state[pending_key] = True
    st.session_state[request_id_key] = (
        int(st.session_state.get(request_id_key, 0)) + 1
    )


def cancel_scroll(target: str) -> None:
    """Discard a stale request without changing that target's request token."""
    if target not in ANCHOR_IDS:
        raise ValueError(f"Unsupported scroll target: {target}")
    st.session_state[SCROLL_PENDING_STATE_KEYS[target]] = False


def consume_scroll_target(state: MutableMapping[str, Any], target: str) -> bool:
    """Consume a matching target without affecting unrelated reruns."""
    pending_key = SCROLL_PENDING_STATE_KEYS[target]
    if not state.get(pending_key, False):
        return False
    state[pending_key] = False
    return True


def render_scroll_anchor(target: str) -> None:
    anchor_id = ANCHOR_IDS[target]
    st.markdown(
        f'<div id="{anchor_id}" class="nova-scroll-anchor" aria-hidden="true"></div>',
        unsafe_allow_html=True,
    )


def render_browser_script(script: str) -> None:
    """Run trusted, constant-generated navigation JavaScript in the app DOM."""
    st.html(script, unsafe_allow_javascript=True)


def render_requested_scroll(target: str) -> bool:
    """Scroll after the target section exists, then clear the one-time request."""
    pending_key = SCROLL_PENDING_STATE_KEYS[target]
    if not st.session_state.get(pending_key, False):
        return False

    anchor_id = ANCHOR_IDS[target]
    request_id_key = SCROLL_REQUEST_ID_STATE_KEYS[target]
    request_id = int(st.session_state.get(request_id_key, 0))
    delay_ms = SCROLL_DELAYS_MS[target]
    trigger_script = f"  window.setTimeout(scrollToTarget, {delay_ms});"
    script = f"""
<script>
(() => {{
  const targetId = {json.dumps(anchor_id)};
  const requestId = {request_id};
  const requestKey = `${{targetId}}:${{requestId}}`;
  const stateRoot = document.documentElement;
  const activeAttribute = "data-aqarflow-active-scroll-request";
  const handledAttribute = `data-aqarflow-handled-${{targetId}}`;
  stateRoot.setAttribute(activeAttribute, requestKey);
  const scrollToTarget = () => {{
    if (stateRoot.getAttribute(activeAttribute) !== requestKey) return;
    if (stateRoot.getAttribute(handledAttribute) === String(requestId)) return;
    const targetElement = document.getElementById(targetId);
    if (targetElement) {{
      stateRoot.setAttribute(handledAttribute, String(requestId));
      const scrollParent = document.querySelector(
        '[data-testid="stAppScrollToBottomContainer"]'
      );
      if (scrollParent) {{
        const targetTop = scrollParent.scrollTop
          + targetElement.getBoundingClientRect().top
          - scrollParent.getBoundingClientRect().top
          - 16;
        scrollParent.scrollTop = Math.max(0, targetTop);
        scrollParent.dispatchEvent(new Event("scroll", {{ bubbles: true }}));
      }} else {{
        targetElement.scrollIntoView({{ behavior: "auto", block: "start" }});
      }}
    }}
  }};
{trigger_script}
}})();
</script>
"""
    render_browser_script(script)
    consume_scroll_target(st.session_state, target)
    return True
