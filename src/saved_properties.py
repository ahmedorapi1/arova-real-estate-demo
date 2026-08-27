from __future__ import annotations

import json
from collections.abc import Iterable

import streamlit as st

from src.models import Property


SAVED_PROPERTIES_STORAGE_KEY = "aqarflow.saved_property_ids.v1"
SAVED_STORAGE_COMPONENT_KEY = "saved_properties_browser_storage"


def normalize_saved_ids(
    values: object,
    *,
    valid_ids: Iterable[str] | None = None,
) -> list[str]:
    if isinstance(values, str):
        try:
            values = json.loads(values)
        except json.JSONDecodeError:
            values = []
    if not isinstance(values, (list, tuple, set)):
        return []
    valid = set(valid_ids) if valid_ids is not None else None
    normalized: list[str] = []
    for value in values:
        property_id = str(value).strip()
        if not property_id or property_id in normalized:
            continue
        if valid is not None and property_id not in valid:
            continue
        normalized.append(property_id)
    return normalized


def toggle_saved_id(saved_ids: Iterable[str], property_id: str) -> list[str]:
    normalized = normalize_saved_ids(list(saved_ids))
    cleaned_id = property_id.strip()
    if not cleaned_id:
        return normalized
    if cleaned_id in normalized:
        return [value for value in normalized if value != cleaned_id]
    return [*normalized, cleaned_id]


def resolve_saved_properties(
    saved_ids: Iterable[str],
    properties: Iterable[Property],
) -> tuple[list[Property], list[str]]:
    property_by_id = {item.property_id: item for item in properties}
    normalized = normalize_saved_ids(list(saved_ids))
    resolved = [property_by_id[value] for value in normalized if value in property_by_id]
    missing = [value for value in normalized if value not in property_by_id]
    return resolved, missing


_BROWSER_STORAGE_JS = """
    export default function({ data, setStateValue }) {
      const normalize = (values) => {
        if (!Array.isArray(values)) return [];
        return [...new Set(values.map((value) => String(value).trim()).filter(Boolean))];
      };
      const fallback = normalize(data.savedIds);
      try {
        if (data.mode === "read") {
          const stored = window.localStorage.getItem(data.storageKey);
          const parsed = stored ? JSON.parse(stored) : [];
          setStateValue("saved_ids", normalize(parsed));
        } else if (data.mode === "write") {
          window.localStorage.setItem(data.storageKey, JSON.stringify(fallback));
          setStateValue("saved_ids", fallback);
        }
      } catch (_error) {
        setStateValue("saved_ids", fallback);
      }
    }
    """


def initialize_saved_state() -> None:
    st.session_state.setdefault("saved_property_ids", [])
    st.session_state.setdefault("saved_storage_loaded", False)
    st.session_state.setdefault("saved_storage_dirty", False)


def set_saved_property_ids(values: Iterable[str]) -> None:
    normalized = normalize_saved_ids(list(values))
    if normalized == st.session_state.get("saved_property_ids", []):
        return
    st.session_state.saved_property_ids = normalized
    st.session_state.saved_storage_loaded = True
    st.session_state.saved_storage_dirty = True


def toggle_saved_property(property_id: str) -> None:
    updated = toggle_saved_id(st.session_state.get("saved_property_ids", []), property_id)
    set_saved_property_ids(updated)


def is_property_saved(property_id: str) -> bool:
    return property_id in st.session_state.get("saved_property_ids", [])


def sync_saved_properties_storage() -> None:
    """Hydrate once from localStorage, then write only after an explicit state change."""
    initialize_saved_state()
    if st.session_state.saved_storage_dirty:
        mode = "write"
    elif not st.session_state.saved_storage_loaded:
        mode = "read"
    else:
        mode = "idle"

    browser_storage = st.components.v2.component(
        "aqarflow_saved_properties_storage",
        js=_BROWSER_STORAGE_JS,
    )
    result = browser_storage(
        data={
            "mode": mode,
            "storageKey": SAVED_PROPERTIES_STORAGE_KEY,
            "savedIds": st.session_state.saved_property_ids,
        },
        default={"saved_ids": None},
        key=SAVED_STORAGE_COMPONENT_KEY,
        on_saved_ids_change=lambda: None,
    )

    if mode == "read" and result.saved_ids is not None:
        st.session_state.saved_property_ids = normalize_saved_ids(result.saved_ids)
        st.session_state.saved_storage_loaded = True
    elif mode == "write":
        st.session_state.saved_storage_dirty = False
