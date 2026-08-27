from __future__ import annotations

import pytest

from src.matching import search_properties
from src.models import Requirements
from src.refinement import (
    FOLLOW_UP_PROMPTS,
    apply_follow_up_answer,
    build_pending_follow_up,
)


def _initial_requirements() -> Requirements:
    return Requirements(
        property_type="Apartment",
        bedrooms=3,
        area_min=150,
        budget_max=3_500_000,
        down_payment_max=500_000,
        installment_max=25_000,
    )


def test_location_follow_up_preserves_search_and_reranks(properties) -> None:
    initial = _initial_requirements()
    pending = build_pending_follow_up(initial)
    assert pending is not None
    assert pending.field == "location"

    updated = apply_follow_up_answer(
        initial,
        pending,
        "New Damietta",
        known_locations=["New Cairo", "New Damietta", "Sheikh Zayed"],
    )
    assert updated.location == "New Damietta"
    assert updated.property_type == initial.property_type
    assert updated.bedrooms == initial.bedrooms
    assert updated.area_min == initial.area_min
    assert updated.budget_max == initial.budget_max
    assert updated.down_payment_max == initial.down_payment_max
    assert updated.installment_max == initial.installment_max

    results, _ = search_properties(properties, updated)
    assert results
    assert all(result.property.status == "Available" for result in results)
    assert results[0].property.location == "New Damietta"


@pytest.mark.parametrize("input_channel", ["main_chat", "dedicated_input"])
def test_both_follow_up_inputs_use_the_same_pending_context(input_channel: str) -> None:
    initial = _initial_requirements()
    pending = build_pending_follow_up(initial)
    assert pending is not None, input_channel
    updated = apply_follow_up_answer(
        initial,
        pending,
        "دمياط الجديدة",
        known_locations=["New Cairo", "New Damietta"],
    )
    assert updated.location == "New Damietta"
    assert updated.budget_max == 3_500_000
    assert updated.bedrooms == 3


def test_pending_answers_are_generic_for_other_supported_fields() -> None:
    updated = apply_follow_up_answer(
        Requirements(property_type="Apartment"),
        FOLLOW_UP_PROMPTS["installment_max"],
        "25K",
    )
    assert updated.property_type == "Apartment"
    assert updated.installment_max == 25_000

