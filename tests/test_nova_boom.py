from __future__ import annotations

from dataclasses import replace

import pytest

from src.ask_nova import NovaContext, answer_nova_query, route_nova_message
from src.company_knowledge import load_company_knowledge
from src.i18n import format_egp_ar
from src.llm import heuristic_extract
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Requirements


FALLBACK_AR = "المعلومة دي مش متوفرة عندي بشكل مؤكد"


def grounded_extractor(
    text: str,
    *,
    known_locations=(),
    existing: Requirements | None = None,
) -> Requirements:
    extracted = heuristic_extract(text, known_locations)
    return existing.merge(extracted) if existing else extracted


def ask(query, properties, projects, *, context=None):
    return answer_nova_query(
        query,
        properties,
        projects,
        load_company_knowledge(),
        context=context,
        requirement_extractor=grounded_extractor,
    )


def test_boom_01_company_info(properties, projects) -> None:
    question = "مكان الشركة فين؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "company_info"
    assert answer.intent == "company_info"
    assert "دمياط الجديدة" in answer.text
    assert FALLBACK_AR not in answer.text


def test_boom_02_working_hours(properties, projects) -> None:
    answer = ask("مواعيد العمل إيه؟", properties, projects)
    assert answer.intent == "company_info"
    assert all(value in answer.text for value in ("السبت", "للخميس", "9", "6", "الجمعة"))
    assert FALLBACK_AR not in answer.text


def test_boom_03_property_recommendation_by_budget(properties, projects) -> None:
    question = "عندي 2 مليون، ترشحلي إيه؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "property_search"
    assert answer.intent == "property_search"
    assert answer.requirements == Requirements(budget_max=2_000_000)
    assert answer.properties or "ملقتش وحدات متاحة" in answer.text
    assert FALLBACK_AR not in answer.text


def test_boom_04_inventory_availability_by_type(properties, projects) -> None:
    question = "هل في محلات متاحة؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    expected = [
        item
        for item in properties
        if item.status == "Available" and item.property_type.lower() in {"shop", "retail", "commercial retail", "commercial"}
    ]
    assert route.intent == "inventory_availability"
    assert answer.intent == "inventory_availability"
    assert answer.requirements is not None
    assert answer.requirements.property_type == "Shop"
    assert len(answer.properties) == min(3, len(expected))
    assert ("مفيش محلات" in answer.text) if not expected else (str(len(expected)) in answer.text)
    assert FALLBACK_AR not in answer.text


def test_boom_05_project_listing(properties, projects) -> None:
    question = "إيه المشاريع المتاحة عندكم؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "project_list"
    assert answer.intent == "project_list"
    assert answer.projects == tuple(projects)
    assert all(project.project_name in answer.text for project in projects)
    assert FALLBACK_AR not in answer.text


def test_boom_06_project_recommendation_requires_grounded_basis(properties, projects) -> None:
    question = "إيه أفضل المشاريع المتاحة؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "project_recommendation"
    assert answer.intent == "project_recommendation"
    assert "حسب السعر، أقل مقدم، ولا الجاهزية للاستلام" in answer.text
    assert not answer.projects
    assert FALLBACK_AR not in answer.text


def test_boom_07_multi_filter_inventory_search(properties, projects) -> None:
    question = "عندكم شقق جاهزة للاستلام في دمياط الجديدة أقل من 3 مليون؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "inventory_availability"
    assert answer.intent == "inventory_availability"
    assert answer.requirements is not None
    assert answer.requirements.property_type == "Apartment"
    assert answer.requirements.delivery_preference == "Ready to Move"
    assert answer.requirements.location == "New Damietta"
    assert answer.requirements.budget_max == 3_000_000
    assert all(item.property_type == "Apartment" for item in answer.properties)
    assert all(item.location == "New Damietta" for item in answer.properties)
    assert all(item.price <= 3_000_000 for item in answer.properties)
    assert FALLBACK_AR not in answer.text


def test_boom_08_explicit_financial_grounding(properties, projects) -> None:
    answer = ask("عايز شقة في حدود 3 مليون ومقدم 500 ألف", properties, projects)
    assert answer.intent == "property_search"
    assert answer.requirements is not None
    assert answer.requirements.budget_max == 3_000_000
    assert answer.requirements.down_payment_max == 500_000
    assert answer.requirements.installment_max is None
    assert FALLBACK_AR not in answer.text


def test_boom_09_qualitative_lowest_down_payment(properties, projects) -> None:
    answer = ask("عايز أقل مقدم", properties, projects)
    assert answer.intent == "property_search"
    assert answer.requirements is not None
    assert answer.requirements.down_payment_max is None
    assert LOWEST_DOWN_PAYMENT_PREFERENCE in answer.requirements.other_preferences
    assert FALLBACK_AR not in answer.text


def test_boom_10_missing_project_context_clarifies(properties, projects) -> None:
    question = "المشروع ده مقدم كام؟"
    route = route_nova_message(question, properties=properties, projects=projects)
    answer = ask(question, properties, projects)
    assert route.intent == "project_details"
    assert route.needs_clarification
    assert answer.intent == "clarification_required"
    assert answer.text == "تقصد أنهي مشروع؟"
    assert not any(character.isdigit() for character in answer.text)
    assert FALLBACK_AR not in answer.text


def test_boom_context_follow_up_resolves_first_property(properties, projects) -> None:
    first = ask("عندي 2 مليون، ترشحلي إيه؟", properties, projects)
    assert first.properties
    context = NovaContext(
        result_property_ids=tuple(item.property_id for item in first.properties),
        requirements=first.requirements or Requirements(),
    )
    answer = ask("الأولى مقدمها كام؟", properties, projects, context=context)
    expected = first.properties[0]
    assert answer.intent == "property_details"
    assert answer.properties == (expected,)
    assert format_egp_ar(expected.down_payment) in answer.text


def test_arabic_property_type_normalization() -> None:
    cases = {
        "عايز شقة": "Apartment",
        "عايز محل": "Shop",
        "عايز مكتب إداري": "Office",
        "عايز عيادة": "Clinic",
        "عايز وحدة تجاري": "Commercial",
    }
    for query, expected in cases.items():
        assert heuristic_extract(query).property_type == expected


def test_inventory_availability_counts_actual_commercial_rows(properties, projects) -> None:
    synthetic_shop = replace(
        properties[0],
        property_id="TEST-SHOP",
        property_type="Shop",
        status="Available",
    )
    answer = ask("هل في محلات متاحة؟", [*properties, synthetic_shop], projects)
    assert answer.intent == "inventory_availability"
    assert "محل واحد" in answer.text
    assert answer.properties == (synthetic_shop,)


def test_project_result_ordinal_resolves_safely(properties, projects) -> None:
    listed = ask("إيه المشاريع المتاحة عندكم؟", properties, projects)
    context = NovaContext(
        result_project_ids=tuple(project.project_id for project in listed.projects)
    )
    answer = ask("المشروع التاني فين؟", properties, projects, context=context)
    expected = projects[1]
    assert answer.intent == "project_details"
    assert answer.projects == (expected,)
    assert expected.location in answer.text


def test_new_search_does_not_reuse_stale_financial_context(properties, projects) -> None:
    stale = NovaContext(
        requirements=Requirements(budget_max=3_000_000, down_payment_max=500_000)
    )
    answer = ask("عندي 2 مليون، ترشحلي إيه؟", properties, projects, context=stale)
    assert answer.requirements == Requirements(budget_max=2_000_000)


def test_property_to_project_context_and_other_project_ordinals(properties, projects) -> None:
    property_ = next(item for item in properties if item.property_id == "P021")
    project = next(item for item in projects if item.project_id == property_.project_id)
    context = NovaContext(result_property_ids=(property_.property_id,))

    project_answer = ask("المشروع ده فين؟", properties, projects, context=context)
    assert project_answer.intent == "project_details"
    assert project_answer.projects == (project,)
    assert project.location in project_answer.text

    context = NovaContext(
        result_property_ids=(property_.property_id,),
        result_project_ids=(project.project_id,),
    )
    comparison = ask(
        "في حاجة أرخص في نفس المشروع؟",
        properties,
        projects,
        context=context,
    )
    assert comparison.intent == "comparison"
    assert comparison.properties
    assert comparison.properties[0].project_id == project.project_id

    others = ask("إيه المشاريع التانية؟", properties, projects, context=context)
    expected_others = tuple(item for item in projects if item.project_id != project.project_id)
    assert others.intent == "project_list"
    assert others.projects == expected_others

    ordinal = ask(
        "المشروع التاني فين؟",
        properties,
        projects,
        context=NovaContext(
            result_project_ids=tuple(item.project_id for item in others.projects)
        ),
    )
    assert ordinal.intent == "project_details"
    assert ordinal.projects == (expected_others[1],)
    assert expected_others[1].location in ordinal.text


@pytest.mark.parametrize(
    ("query", "expected"),
    (
        ("مكان الشركة فين؟", "company_info"),
        ("سياسة الحجز؟", "company_policy"),
        ("عندي 2 مليون، ترشحلي إيه؟", "property_search"),
        ("هل في محلات متاحة؟", "inventory_availability"),
        ("المقدم كام؟", "property_details"),
        ("إيه المشاريع المتاحة عندكم؟", "project_list"),
        ("المشروع ده فين؟", "project_details"),
        ("إيه أفضل المشاريع المتاحة؟", "project_recommendation"),
        ("قارنلي بين أول وحدتين", "comparison"),
        ("إيه الأفضل؟", "clarification_required"),
        ("يعني إيه مقدم؟", "general_real_estate"),
        ("سؤال غير معروف تمامًا", "unknown"),
    ),
)
def test_router_core_intents(query, expected, properties, projects) -> None:
    assert route_nova_message(
        query,
        properties=properties,
        projects=projects,
    ).intent == expected
