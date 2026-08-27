from __future__ import annotations

import json
from collections.abc import MutableMapping
from typing import Any

import streamlit as st


SCROLL_TARGET_STATE_KEY = "scroll_target"
SCROLL_REQUEST_ID_STATE_KEY = "scroll_request_id"
SEARCH_RESULTS_TARGET = "results"
PROPERTY_DETAILS_TARGET = "details"
LEAD_FORM_TARGET = "interest"

ANCHOR_IDS = {
    SEARCH_RESULTS_TARGET: "nova-search-results",
    PROPERTY_DETAILS_TARGET: "selected-property-details",
    LEAD_FORM_TARGET: "interest",
}


def request_scroll(target: str) -> None:
    """Queue one supported scroll target for the next completed render."""
    if target not in ANCHOR_IDS:
        raise ValueError(f"Unsupported scroll target: {target}")
    st.session_state[SCROLL_TARGET_STATE_KEY] = target
    st.session_state[SCROLL_REQUEST_ID_STATE_KEY] = (
        int(st.session_state.get(SCROLL_REQUEST_ID_STATE_KEY, 0)) + 1
    )


def consume_scroll_target(state: MutableMapping[str, Any], target: str) -> bool:
    """Consume a matching target without affecting unrelated reruns."""
    if state.get(SCROLL_TARGET_STATE_KEY) != target:
        return False
    state[SCROLL_TARGET_STATE_KEY] = None
    return True


def render_scroll_anchor(target: str) -> None:
    anchor_id = ANCHOR_IDS[target]
    st.markdown(
        f'<div id="{anchor_id}" class="nova-scroll-anchor" aria-hidden="true"></div>',
        unsafe_allow_html=True,
    )


def render_browser_script(script: str) -> None:
    """Run trusted application JavaScript without using Streamlit's removed API."""
    if hasattr(st, "iframe"):
        st.iframe(script, height=1, tab_index=-1)
        return
    # Compatibility for older Streamlit releases that predate ``st.iframe``.
    st.components.v1.html(script, height=0, scrolling=False)


def render_requested_scroll(target: str) -> bool:
    """Scroll after the target section exists, then clear the one-time request."""
    if st.session_state.get(SCROLL_TARGET_STATE_KEY) != target:
        return False

    anchor_id = ANCHOR_IDS[target]
    request_id = int(st.session_state.get(SCROLL_REQUEST_ID_STATE_KEY, 0))
    script = f"""
<script>
(() => {{
  const targetId = {json.dumps(anchor_id)};
  const requestId = {request_id};
  const requestKey = `${{targetId}}:${{requestId}}`;
  const scrollToTarget = () => {{
    if (window.parent.__aqarflowLastScrollRequest === requestKey) return;
    const targetElement = window.parent.document.getElementById(targetId);
    if (targetElement) {{
      window.parent.__aqarflowLastScrollRequest = requestKey;
      targetElement.scrollIntoView({{ behavior: "smooth", block: "start" }});
    }}
  }};
  window.setTimeout(scrollToTarget, 75);
}})();
</script>
"""
    render_browser_script(script)
    consume_scroll_target(st.session_state, target)
    return True
