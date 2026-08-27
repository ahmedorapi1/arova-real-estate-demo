from __future__ import annotations

import re

from src.ask_nova import (
    NOVA_SYSTEM_PROMPT,
    NovaContext,
    answer_nova_query,
    route_nova_message,
)
from src.company_knowledge import load_company_knowledge
from src.llm import heuristic_extract
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Requirements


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


def test_company_information_comes_from_separate_demo_knowledge(properties, projects) -> None:
    office = ask("Where is your office?", properties, projects)
    hours = ask("What are your working hours?", properties, projects)
    assert office.intent == "company_info"
    assert "New Damietta, Central Area, Damietta, Egypt" in office.text
    assert "Saturday – Thursday" in hours.text
    assert "Friday: Closed" in hours.text


def test_arabic_company_question_gets_arabic_answer(properties, projects) -> None:
    answer = ask("ما هي مواعيد العمل؟", properties, projects)
    assert answer.intent == "company_info"
    assert "من السبت للخميس" in answer.text
    assert "الجمعة إجازة" in answer.text


def test_company_policy_is_grounded_and_bilingual(properties, projects) -> None:
    english = ask("What is your cancellation policy?", properties, projects)
    arabic = ask("ما هي سياسة الحجز؟", properties, projects)
    assert english.intent == "company_policy"
    assert "depend on the developer and the specific project" in english.text
    assert arabic.intent == "company_policy"
    assert "الشروط النهائية" in arabic.text


def test_project_list_uses_existing_project_records(properties, projects) -> None:
    answer = ask("What projects do you currently have?", properties, projects)
    assert answer.intent == "project_list"
    assert answer.projects == tuple(projects)
    assert all(project.project_name in answer.text for project in projects)


def test_english_property_search_reuses_available_only_matcher(properties, projects) -> None:
    answer = ask("Show me 3-bedroom apartments.", properties, projects)
    assert answer.intent == "property_search"
    assert answer.properties
    assert all(item.status == "Available" for item in answer.properties)
    assert all(item.property_type == "Apartment" for item in answer.properties)
    assert all(item.bedrooms == 3 for item in answer.properties)


def test_arabic_budget_search_uses_existing_inventory(properties, projects) -> None:
    answer = ask("عايز شقة أقل من 3 مليون", properties, projects)
    assert answer.intent == "property_search"
    assert answer.requirements is not None
    assert answer.requirements.budget_max == 3_000_000
    assert answer.properties
    assert all(item.status == "Available" for item in answer.properties)
    assert all(item.price <= 3_000_000 for item in answer.properties)


def test_follow_up_search_merges_active_chat_requirements(properties, projects) -> None:
    first = ask("I need an apartment under 3M", properties, projects)
    context = NovaContext(
        requirements=first.requirements or Requirements(),
        result_property_ids=tuple(item.property_id for item in first.properties),
    )
    second = ask("Only show me 3 bedrooms", properties, projects, context=context)
    assert second.requirements is not None
    assert second.requirements.budget_max == 3_000_000
    assert second.requirements.bedrooms == 3
    assert all(item.status == "Available" for item in second.properties)


def test_lowest_down_payment_compares_only_available_inventory(properties, projects) -> None:
    answer = ask(
        "Which available unit has the lowest down payment?",
        properties,
        projects,
    )
    available = [item for item in properties if item.status == "Available"]
    expected = min(available, key=lambda item: item.down_payment)
    assert answer.intent == "comparison"
    assert answer.properties == (expected,)
    assert f"{expected.down_payment:,.0f} EGP" in answer.text


def test_current_property_context_resolves_referential_question(properties, projects) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    answer = ask(
        "What's the down payment?",
        properties,
        projects,
        context=NovaContext(current_property_id=item.property_id),
    )
    assert answer.intent == "property_details"
    assert answer.properties == (item,)
    assert f"{item.down_payment:,.0f} EGP" in answer.text


def test_current_project_context_and_unknown_guardrail(properties, projects) -> None:
    project = projects[0]
    overview = ask(
        "Tell me more about this project.",
        properties,
        projects,
        context=NovaContext(current_project_id=project.project_id),
    )
    unsupported = ask(
        f"What discount is guaranteed in {project.project_name}?",
        properties,
        projects,
    )
    assert overview.intent == "project_details"
    assert project.description in overview.text
    assert "don't have confirmed information" in unsupported.text
    assert "%" not in unsupported.text


def test_requirement_extractor_receives_locations_not_inventory(properties, projects) -> None:
    observed = {}

    def spy(text, *, known_locations=(), existing=None):
        observed["text"] = text
        observed["locations"] = tuple(known_locations)
        observed["existing"] = existing
        return Requirements(property_type="Apartment", bedrooms=2)

    answer_nova_query(
        "Show me two-bedroom apartments",
        properties,
        projects,
        load_company_knowledge(),
        requirement_extractor=spy,
    )
    assert observed["text"] == "Show me two-bedroom apartments"
    assert set(observed["locations"]) == {item.location for item in properties}
    assert not any(item.title in observed["text"] for item in properties)


def test_empty_inventory_returns_a_real_no_results_answer(projects) -> None:
    answer = ask("Show me ready-to-move properties", [], projects)
    assert answer.properties == ()
    assert "couldn't find available properties" in answer.text


def test_system_prompt_contains_inventory_and_legal_guardrails() -> None:
    assert "Never invent prices" in NOVA_SYSTEM_PROMPT
    assert "delivery dates" in NOVA_SYSTEM_PROMPT
    assert "legal terms" in NOVA_SYSTEM_PROMPT
    assert "Arabic by default" in NOVA_SYSTEM_PROMPT


def test_reported_arabic_company_location_question_uses_knowledge(properties, projects) -> None:
    answer = ask("الشركة مقرها فين؟", properties, projects)
    assert answer.intent == "company_info"
    assert "دمياط الجديدة" in answer.text
    assert "المعلومة دي مش متوفرة" not in answer.text


def test_arabic_hours_and_whatsapp_variants_use_company_knowledge(properties, projects) -> None:
    hours = ask("مواعيد العمل؟", properties, projects)
    whatsapp = ask("رقم الواتساب؟", properties, projects)
    assert all(value in hours.text for value in ("9", "6", "الجمعة", "إجازة"))
    assert "+20 100 000 0000" in whatsapp.text


def test_arabic_payment_policy_is_grounded_without_invented_numbers(properties, projects) -> None:
    answer = ask("نظام الدفع ازاي؟", properties, projects)
    assert answer.intent == "company_policy"
    assert "أنظمة السداد بتختلف" in answer.text
    assert "المعلومة دي مش متوفرة" not in answer.text
    assert not re.search(r"\d|%", answer.text)


def test_arabic_reservation_and_cancellation_route_to_distinct_policies(properties, projects) -> None:
    reservation = ask("سياسة الحجز؟", properties, projects)
    cancellation = ask("ينفع ألغي الحجز؟", properties, projects)
    assert reservation.intent == "company_policy"
    assert "قيمة ومدة الحجز" in reservation.text
    assert cancellation.intent == "company_policy"
    assert "الإلغاء والاسترداد" in cancellation.text


def test_down_payment_without_unit_context_asks_for_clarification(properties, projects) -> None:
    answer = ask("المقدم كام؟", properties, projects)
    assert answer.intent == "clarification_required"
    assert answer.text == "تقصد مقدم أنهي وحدة أو مشروع؟"
    assert not re.search(r"\d", answer.text)


def test_arabic_property_search_still_verifies_explicit_financial_values(properties, projects) -> None:
    answer = ask(
        "عايز شقة بحد أقصى 3 مليون ومقدم 500 ألف",
        properties,
        projects,
    )
    assert answer.intent == "property_search"
    assert answer.requirements is not None
    assert answer.requirements.budget_max == 3_000_000
    assert answer.requirements.down_payment_max == 500_000
    assert answer.match_results
    assert all(item.property.status == "Available" for item in answer.match_results)


def test_arabic_lowest_down_payment_remains_qualitative(properties, projects) -> None:
    answer = ask("عايز أقل مقدم", properties, projects)
    assert answer.intent == "property_search"
    assert answer.requirements is not None
    assert answer.requirements.down_payment_max is None
    assert LOWEST_DOWN_PAYMENT_PREFERENCE in answer.requirements.other_preferences


def test_company_faq_does_not_consume_stale_search_requirements(properties, projects) -> None:
    context = NovaContext(requirements=Requirements(budget_max=3_000_000))
    answer = ask("عنوان الشركة إيه؟", properties, projects, context=context)
    assert answer.intent == "company_info"
    assert "دمياط الجديدة" in answer.text
    assert "3,000,000" not in answer.text
    assert "٣٬٠٠٠٬٠٠٠" not in answer.text


def test_arabic_project_list_and_specific_property_context_are_grounded(properties, projects) -> None:
    projects_answer = ask("عندكم مشاريع إيه؟", properties, projects)
    item = next(value for value in properties if value.property_id == "P006")
    property_answer = ask(
        "الوحدة دي مقدمها كام؟",
        properties,
        projects,
        context=NovaContext(current_property_id=item.property_id),
    )
    assert projects_answer.intent == "project_list"
    assert projects_answer.projects == tuple(projects)
    assert property_answer.intent == "property_details"
    assert property_answer.properties == (item,)
    assert format(item.down_payment, ",.0f") in property_answer.text


def test_result_ordinal_resolves_against_current_nova_results(properties, projects) -> None:
    first = ask("وريني شقق أقل من 3 مليون", properties, projects)
    assert first.properties
    context = NovaContext(
        result_property_ids=tuple(item.property_id for item in first.properties),
        requirements=first.requirements or Requirements(),
    )
    follow_up = ask("الأولى مقدمها كام؟", properties, projects, context=context)
    assert follow_up.intent == "property_details"
    assert follow_up.properties == (first.properties[0],)


def test_router_exposes_all_supported_grounded_domains(properties, projects) -> None:
    item = properties[0]
    project = projects[0]
    assert route_nova_message("الشركة فين؟").intent == "company_info"
    assert route_nova_message("سياسة الحجز؟").intent == "company_policy"
    assert route_nova_message("عايز شقة", properties=properties).intent == "property_search"
    assert route_nova_message("المقدم كام؟").intent == "property_details"
    assert route_nova_message(
        "الوحدة دي كام متر؟",
        NovaContext(current_property_id=item.property_id),
        properties=properties,
    ).intent == "property_details"
    assert route_nova_message(
        "المشروع ده فين؟",
        NovaContext(current_project_id=project.project_id),
        projects=projects,
    ).intent == "project_details"
    assert route_nova_message("قارنلي بين أول وحدتين").intent == "comparison"
    assert route_nova_message("يعني إيه مقدم؟").intent == "general_real_estate"
    assert route_nova_message("سؤال غير معروف تمامًا").intent == "unknown"


def test_required_exact_arabic_query_matrix(properties, projects) -> None:
    answers = {
        query: ask(query, properties, projects)
        for query in (
            "الشركة مقرها فين؟",
            "مواعيد العمل؟",
            "نظام الدفع ازاي؟",
            "سياسة الحجز؟",
            "ينفع ألغي الحجز؟",
            "المقدم كام؟",
            "عايز شقة أقل من 3 مليون ومقدم 500 ألف",
            "عندكم مشاريع إيه؟",
            "الوحدة دي مقدمها كام؟",
        )
    }
    assert answers["الشركة مقرها فين؟"].intent == "company_info"
    assert answers["مواعيد العمل؟"].intent == "company_info"
    assert answers["نظام الدفع ازاي؟"].intent == "company_policy"
    assert answers["سياسة الحجز؟"].intent == "company_policy"
    assert answers["ينفع ألغي الحجز؟"].intent == "company_policy"
    assert answers["المقدم كام؟"].intent == "clarification_required"
    search = answers["عايز شقة أقل من 3 مليون ومقدم 500 ألف"]
    assert search.intent == "property_search"
    assert search.requirements is not None
    assert search.requirements.budget_max == 3_000_000
    assert search.requirements.down_payment_max == 500_000
    assert answers["عندكم مشاريع إيه؟"].intent == "project_list"
    assert answers["الوحدة دي مقدمها كام؟"].intent == "clarification_required"
    assert all(re.search(r"[\u0600-\u06ff]", answer.text) for answer in answers.values())
