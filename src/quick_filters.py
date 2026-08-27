from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Requirements


@dataclass(frozen=True)
class QuickFilter:
    filter_id: str
    label_key: str
    requirements: Requirements


QUICK_FILTERS = (
    QuickFilter(
        "apartment_under_3m",
        "quick.under_3m",
        Requirements(property_type="Apartment", budget_max=3_000_000),
    ),
    QuickFilter(
        "three_bedrooms",
        "quick.three_bedrooms",
        Requirements(bedrooms=3),
    ),
    QuickFilter(
        "ready_to_move",
        "quick.ready",
        Requirements(delivery_preference="Ready to Move"),
    ),
    QuickFilter(
        "lowest_down_payment",
        "quick.low_deposit",
        Requirements(other_preferences=(LOWEST_DOWN_PAYMENT_PREFERENCE,)),
    ),
)

QUICK_FILTER_BY_ID = {item.filter_id: item for item in QUICK_FILTERS}


def normalize_quick_filter_ids(values: Iterable[str]) -> list[str]:
    normalized: list[str] = []
    for value in values:
        filter_id = str(value).strip()
        if filter_id in QUICK_FILTER_BY_ID and filter_id not in normalized:
            normalized.append(filter_id)
    return normalized


def toggle_quick_filter_id(selected_ids: Iterable[str], filter_id: str) -> list[str]:
    selected = normalize_quick_filter_ids(selected_ids)
    if filter_id not in QUICK_FILTER_BY_ID:
        return selected
    if filter_id in selected:
        return [value for value in selected if value != filter_id]
    return [*selected, filter_id]


def requirements_from_quick_filters(selected_ids: Iterable[str]) -> Requirements:
    requirements = Requirements()
    for filter_id in normalize_quick_filter_ids(selected_ids):
        requirements = requirements.merge(QUICK_FILTER_BY_ID[filter_id].requirements)
    return requirements


def merge_query_and_quick_requirements(
    query_requirements: Requirements,
    selected_ids: Iterable[str],
) -> Requirements:
    """Apply explicit chip selections on top of the current grounded query only."""
    return query_requirements.merge(requirements_from_quick_filters(selected_ids))
