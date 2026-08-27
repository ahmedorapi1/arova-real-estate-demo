from __future__ import annotations

from dataclasses import replace

from src.matching import available_properties, payment_summary, score_property, search_properties
from src.models import Requirements


def test_unavailable_inventory_is_always_excluded(properties) -> None:
    results, _ = search_properties(properties, Requirements(), limit=20)
    assert results
    assert all(result.property.status == "Available" for result in results)
    assert "P004" not in {result.property.property_id for result in results}
    assert "P005" not in {result.property.property_id for result in results}


def test_hard_filters_return_grounded_exact_matches(properties) -> None:
    requirements = Requirements(
        property_type="Apartment",
        location="New Damietta",
        budget_max=4_000_000,
        bedrooms=3,
        down_payment_max=700_000,
    )
    results, relaxed = search_properties(properties, requirements)
    ids = {result.property.property_id for result in results}
    assert {"P006", "P007", "P017"}.issubset(ids)
    assert not relaxed


def test_smart_relaxation_is_disclosed(properties) -> None:
    requirements = Requirements(
        property_type="Apartment",
        location="New Damietta",
        budget_max=3_400_000,
        bedrooms=3,
        down_payment_max=600_000,
    )
    results, relaxed = search_properties(properties, requirements)
    assert relaxed is True
    assert results
    assert any(result.relaxed_constraints for result in results)
    assert all(result.property.status == "Available" for result in results)


def test_ranking_rewards_a_closer_budget_and_bedroom_match(properties) -> None:
    base = next(item for item in properties if item.property_id == "P006")
    weaker = replace(base, property_id="X", price=4_500_000, bedrooms=2)
    requirements = Requirements(budget_max=4_000_000, bedrooms=3)
    strong_score, _ = score_property(base, requirements)
    weak_score, _ = score_property(weaker, requirements)
    assert strong_score > weak_score
    assert 1 <= strong_score <= 99


def test_payment_calculation_preserves_official_installment(properties) -> None:
    item = next(item for item in properties if item.property_id == "P001")
    summary = payment_summary(item)
    assert summary["remaining_balance"] == item.price - item.down_payment
    assert summary["installment_amount"] == item.installment_amount
    assert summary["number_of_installments"] == 96


def test_missing_inventory_returns_empty_result() -> None:
    results, relaxed = search_properties([], Requirements(property_type="Apartment"))
    assert results == []
    assert relaxed is False

