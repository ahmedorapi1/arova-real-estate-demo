from __future__ import annotations

import json

from src.llm import extract_requirements, heuristic_extract, parse_amount
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE


def _model_payload(**changes) -> str:
    payload = {
        "property_type": None,
        "location": None,
        "budget_max": None,
        "down_payment_max": None,
        "installment_max": None,
        "bedrooms": None,
        "area_min": None,
        "purpose": None,
        "finishing": None,
        "delivery_preference": None,
        "other_preferences": [],
    }
    payload.update(changes)
    return json.dumps(payload)


def test_parse_compact_amounts() -> None:
    assert parse_amount("4", "M") == 4_000_000
    assert parse_amount("700", "k") == 700_000
    assert parse_amount("3.5", "million") == 3_500_000


def test_extracts_english_requirements() -> None:
    result = heuristic_extract(
        "I need a 3-bedroom apartment in New Cairo under 4M with a down payment of 650k",
        ["New Cairo", "New Damietta"],
    )
    assert result.property_type == "Apartment"
    assert result.location == "New Cairo"
    assert result.bedrooms == 3
    assert result.budget_max == 4_000_000
    assert result.down_payment_max == 650_000


def test_extracts_mixed_egyptian_arabic() -> None:
    result = heuristic_extract(
        "عايز apartment 3 bedrooms في حدود 4 مليون ومقدم 600k في New Damietta",
        ["New Cairo", "New Damietta"],
    )
    assert result.property_type == "Apartment"
    assert result.location == "New Damietta"
    assert result.bedrooms == 3
    assert result.budget_max == 4_000_000
    assert result.down_payment_max == 600_000


def test_bedrooms_only_does_not_acquire_model_invented_budget(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: _model_payload(
            property_type="Apartment",
            bedrooms=3,
            budget_max=800_000,
            down_payment_max=200_000,
            installment_max=12_000,
        ),
    )

    result = extract_requirements("عايز شقة 3 غرف")

    assert result.property_type == "Apartment"
    assert result.bedrooms == 3
    assert result.budget_max is None
    assert result.down_payment_max is None
    assert result.installment_max is None


def test_lowest_down_payment_is_qualitative_not_numeric(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: _model_payload(
            property_type="Apartment",
            bedrooms=3,
            budget_max=800_000,
            down_payment_max=100_000,
        ),
    )

    result = extract_requirements("عايز شقة 3 غرف وأقل مقدم")

    assert result.budget_max is None
    assert result.down_payment_max is None
    assert result.installment_max is None
    assert LOWEST_DOWN_PAYMENT_PREFERENCE in result.other_preferences


def test_explicit_budget_is_kept_from_customer_evidence(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: _model_payload(budget_max=800_000),
    )

    result = extract_requirements("عايز شقة في حدود 3.5 مليون")

    assert result.budget_max == 3_500_000


def test_explicit_down_payment_is_kept_from_customer_evidence(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.llm.generate_answer",
        lambda *args, **kwargs: _model_payload(down_payment_max=800_000),
    )

    result = extract_requirements("عايز شقة مقدم 500 ألف")

    assert result.down_payment_max == 500_000


def test_egyptian_arabic_max_down_payment_phrase_is_preserved() -> None:
    result = heuristic_extract(
        "عايز شقة في دمياط الجديدة، 3 غرف، "
        "أقل من 3 مليون، والمقدم مايزدش عن 500 ألف، "
        "وتكون جاهزة للاستلام",
        ["New Damietta"],
    )

    assert result.property_type == "Apartment"
    assert result.location == "New Damietta"
    assert result.bedrooms == 3
    assert result.budget_max == 3_000_000
    assert result.down_payment_max == 500_000
    assert result.delivery_preference == "Ready to Move"
