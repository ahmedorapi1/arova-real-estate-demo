from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, MatchResult, Property, Requirements
from src.utils import normalize_text


MATCH_WEIGHTS = {
    "budget": 0.32,
    "location": 0.22,
    "unit": 0.22,
    "payment": 0.17,
    "other": 0.07,
}

NEARBY_LOCATIONS = {
    "new cairo": {"mostakbal city", "madinaty", "cairo"},
    "mostakbal city": {"new cairo", "madinaty"},
    "new damietta": {"damietta", "ras el bar"},
    "sheikh zayed": {"6th of october", "new giza", "west cairo"},
    "6th of october": {"sheikh zayed", "new giza", "west cairo"},
}


def available_properties(properties: Iterable[Property]) -> list[Property]:
    return [item for item in properties if normalize_text(item.status) == "available"]


def _same_text(expected: str | None, actual: str) -> bool:
    if not expected:
        return True
    left, right = normalize_text(expected), normalize_text(actual)
    return left in right or right in left


def _location_score(expected: str | None, actual: str) -> float:
    if not expected:
        return 1.0
    wanted, found = normalize_text(expected), normalize_text(actual)
    if wanted in found or found in wanted:
        return 1.0
    if found in NEARBY_LOCATIONS.get(wanted, set()) or wanted in NEARBY_LOCATIONS.get(found, set()):
        return 0.65
    return 0.2


def _delivery_matches(preference: str | None, delivery: str) -> bool:
    if not preference:
        return True
    wanted, actual = normalize_text(preference), normalize_text(delivery)
    if any(token in wanted for token in ("ready", "immediate", "جاهز", "فوري")):
        return any(token in actual for token in ("ready", "immediate", "جاهز", "delivered"))
    return wanted in actual or actual in wanted


def strict_match(item: Property, req: Requirements) -> bool:
    return all(
        (
            req.budget_max is None or item.price <= req.budget_max,
            req.down_payment_max is None or item.down_payment <= req.down_payment_max,
            req.installment_max is None or item.installment_amount <= req.installment_max,
            req.bedrooms is None or item.bedrooms == req.bedrooms,
            req.area_min is None or item.area_m2 >= req.area_min,
            _same_text(req.property_type, item.property_type),
            _location_score(req.location, item.location) == 1.0,
            _same_text(req.finishing, item.finishing),
            _delivery_matches(req.delivery_preference, item.delivery_date),
        )
    )


def relaxed_constraints(item: Property, req: Requirements) -> tuple[str, ...] | None:
    changes: list[str] = []
    if req.budget_max and item.price > req.budget_max:
        over = item.price / req.budget_max - 1
        if over > 0.15:
            return None
        changes.append(f"Price is {over:.0%} above your budget")
    if req.down_payment_max and item.down_payment > req.down_payment_max:
        over = item.down_payment / req.down_payment_max - 1
        if over > 0.20:
            return None
        changes.append(f"Down payment is {over:.0%} above your limit")
    if req.installment_max and item.installment_amount > req.installment_max:
        over = item.installment_amount / req.installment_max - 1
        if over > 0.20:
            return None
        changes.append(f"Installment is {over:.0%} above your limit")
    if req.bedrooms is not None and item.bedrooms != req.bedrooms:
        if abs(item.bedrooms - req.bedrooms) > 1:
            return None
        changes.append(f"Offers {item.bedrooms} bedrooms instead of {req.bedrooms}")
    if req.area_min and item.area_m2 < req.area_min:
        shortfall = 1 - item.area_m2 / req.area_min
        if shortfall > 0.15:
            return None
        changes.append(f"Area is {shortfall:.0%} below your preference")
    if req.property_type and not _same_text(req.property_type, item.property_type):
        return None
    location_score = _location_score(req.location, item.location)
    if req.location and location_score < 1:
        if location_score < 0.6:
            return None
        changes.append(f"Located nearby in {item.location}")
    if req.finishing and not _same_text(req.finishing, item.finishing):
        changes.append(f"Finishing is {item.finishing}")
    if req.delivery_preference and not _delivery_matches(req.delivery_preference, item.delivery_date):
        changes.append(f"Delivery is {item.delivery_date}")
    return tuple(changes)


def _ratio_score(actual: float, maximum: float | None) -> float:
    if not maximum:
        return 1.0
    if actual <= maximum:
        return min(1.0, 0.78 + 0.22 * (1 - actual / maximum))
    return max(0.0, 1 - ((actual / maximum) - 1) * 3)


def score_property(
    item: Property,
    req: Requirements,
    *,
    lowest_candidate_down_payment: float | None = None,
) -> tuple[int, tuple[str, ...]]:
    category_scores: dict[str, float] = {}
    reasons: list[str] = []

    if req.budget_max:
        category_scores["budget"] = _ratio_score(item.price, req.budget_max)
        if item.price <= req.budget_max:
            reasons.append("Within your stated budget")

    if req.location:
        category_scores["location"] = _location_score(req.location, item.location)
        if category_scores["location"] == 1:
            reasons.append(f"In {item.location}, as requested")

    unit_scores: list[float] = []
    if req.property_type:
        matched = _same_text(req.property_type, item.property_type)
        unit_scores.append(1.0 if matched else 0.15)
        if matched:
            reasons.append(f"{item.property_type} matches your preferred type")
    if req.bedrooms is not None:
        difference = abs(item.bedrooms - req.bedrooms)
        unit_scores.append(max(0.0, 1 - difference * 0.35))
        if difference == 0:
            reasons.append(f"{item.bedrooms} bedrooms as requested")
    if req.area_min:
        unit_scores.append(min(1.0, item.area_m2 / req.area_min))
        if item.area_m2 >= req.area_min:
            reasons.append(f"Meets your {req.area_min:,.0f} m² minimum")
    if unit_scores:
        category_scores["unit"] = sum(unit_scores) / len(unit_scores)

    payment_scores: list[float] = []
    if req.down_payment_max:
        payment_scores.append(_ratio_score(item.down_payment, req.down_payment_max))
        if item.down_payment <= req.down_payment_max:
            reasons.append("Down payment is within your limit")
    if req.installment_max:
        payment_scores.append(_ratio_score(item.installment_amount, req.installment_max))
        if item.installment_amount <= req.installment_max:
            reasons.append("Installment fits your monthly limit")
    if (
        LOWEST_DOWN_PAYMENT_PREFERENCE in req.other_preferences
        and lowest_candidate_down_payment
        and item.down_payment > 0
    ):
        payment_scores.append(
            max(0.2, min(1.0, lowest_candidate_down_payment / item.down_payment))
        )
        if item.down_payment == lowest_candidate_down_payment:
            reasons.append("Among the lowest listed down payments")
    if payment_scores:
        category_scores["payment"] = sum(payment_scores) / len(payment_scores)

    other_scores: list[float] = []
    if req.finishing:
        match = _same_text(req.finishing, item.finishing)
        other_scores.append(1.0 if match else 0.4)
        if match:
            reasons.append(f"{item.finishing} finishing as preferred")
    if req.delivery_preference:
        match = _delivery_matches(req.delivery_preference, item.delivery_date)
        other_scores.append(1.0 if match else 0.35)
        if match:
            reasons.append(f"Delivery preference met: {item.delivery_date}")
    if other_scores:
        category_scores["other"] = sum(other_scores) / len(other_scores)

    if not category_scores:
        return 75, ("Available in the current collection",)
    total_weight = sum(MATCH_WEIGHTS[key] for key in category_scores)
    weighted = sum(MATCH_WEIGHTS[key] * score for key, score in category_scores.items())
    score = round(100 * weighted / total_weight)
    return max(1, min(99, score)), tuple(reasons[:5] or ["Closest available option"])


def _apply_labels(results: list[MatchResult]) -> list[MatchResult]:
    if not results:
        return results
    labelled = [replace(results[0], label="Best Match")]
    if len(results) == 1:
        return labelled
    value_index = min(range(1, len(results)), key=lambda index: results[index].property.price)
    for index in range(1, len(results)):
        label = "Best Value" if index == value_index else "Alternative Option"
        labelled.append(replace(results[index], label=label))
    return labelled


def search_properties(
    properties: Iterable[Property], req: Requirements, limit: int = 3
) -> tuple[list[MatchResult], bool]:
    available = available_properties(properties)
    exact = [item for item in available if strict_match(item, req)]
    candidates: list[tuple[Property, tuple[str, ...]]] = [(item, ()) for item in exact]

    if len(candidates) < limit:
        exact_ids = {item.property_id for item in exact}
        for item in available:
            if item.property_id in exact_ids:
                continue
            changes = relaxed_constraints(item, req)
            if changes is not None:
                candidates.append((item, changes))

    # Last-resort alternatives are still grounded and every violated preference is disclosed.
    if not candidates and available:
        for item in available:
            changes: list[str] = []
            if req.property_type and not _same_text(req.property_type, item.property_type):
                changes.append(f"Property type is {item.property_type}")
            if req.location and _location_score(req.location, item.location) < 1:
                changes.append(f"Located in {item.location}")
            if req.budget_max and item.price > req.budget_max:
                changes.append("Above your stated budget")
            if req.bedrooms is not None and item.bedrooms != req.bedrooms:
                changes.append(f"Offers {item.bedrooms} bedrooms")
            candidates.append((item, tuple(changes or ["Closest available alternative"])))

    valid_down_payments = [
        item.down_payment for item, _ in candidates if item.down_payment > 0
    ]
    lowest_candidate_down_payment = (
        min(valid_down_payments)
        if LOWEST_DOWN_PAYMENT_PREFERENCE in req.other_preferences
        and valid_down_payments
        else None
    )
    ranked: list[MatchResult] = []
    for item, changes in candidates:
        score, reasons = score_property(
            item,
            req,
            lowest_candidate_down_payment=lowest_candidate_down_payment,
        )
        penalty = min(12, 3 * len(changes))
        ranked.append(
            MatchResult(
                property=item,
                score=max(1, score - penalty),
                reasons=reasons,
                relaxed_constraints=changes,
            )
        )
    ranked.sort(key=lambda result: (-result.score, result.property.price))
    chosen = _apply_labels(ranked[:limit])
    return chosen, any(result.relaxed_constraints for result in chosen)


def payment_summary(item: Property) -> dict[str, float | str]:
    remaining = max(0.0, item.price - item.down_payment)
    frequency = normalize_text(item.installment_frequency)
    periods_per_year = {"monthly": 12, "quarterly": 4, "semi annual": 2, "annual": 1}.get(
        frequency, 0
    )
    return {
        "price": item.price,
        "down_payment": item.down_payment,
        "remaining_balance": remaining,
        "installment_amount": item.installment_amount,
        "frequency": item.installment_frequency,
        "duration_years": item.installment_years,
        "number_of_installments": periods_per_year * item.installment_years if periods_per_year else "—",
    }
