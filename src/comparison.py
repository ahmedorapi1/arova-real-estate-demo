from __future__ import annotations

from src.models import MatchResult, Property
from src.utils import format_egp


def comparison_summary(items: list[Property]) -> str:
    if len(items) < 2:
        return "Select one more property to see a grounded comparison."
    least_expensive = min(items, key=lambda item: item.price)
    largest = max(items, key=lambda item: item.area_m2)
    lowest_installment = min(items, key=lambda item: item.installment_amount)
    statements = [f"{least_expensive.title} has the lowest total price at {format_egp(least_expensive.price)}"]
    if largest.property_id != least_expensive.property_id:
        statements.append(f"{largest.title} offers the most space at {largest.area_m2:,.0f} m²")
    if lowest_installment.property_id not in {least_expensive.property_id, largest.property_id}:
        statements.append(
            f"{lowest_installment.title} has the lowest listed installment at "
            f"{format_egp(lowest_installment.installment_amount)} per {lowest_installment.installment_frequency.lower()}"
        )
    return ". ".join(statements) + "."


def find_match_result(results: list[MatchResult], property_id: str) -> MatchResult | None:
    return next((result for result in results if result.property.property_id == property_id), None)

