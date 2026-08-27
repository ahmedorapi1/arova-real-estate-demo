from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable

from src.comparison import comparison_summary
from src.company_knowledge import (
    CompanyKnowledge,
    answer_company_topic,
    answer_policy_topic,
    company_topic,
    policy_topic,
    unconfirmed_answer,
)
from src.i18n import (
    comparison_summary_ar,
    delivery_ar,
    finishing_ar,
    format_area_ar,
    format_egp_ar,
    format_years_ar,
    frequency_ar,
    property_type_ar,
    status_ar,
    use_arabic_response,
)
from src.knowledge import (
    answer_project_inventory_question,
    answer_project_question,
    is_project_inventory_question,
)
from src.llm import extract_requirements, heuristic_extract
from src.matching import available_properties, search_properties, strict_match
from src.models import MatchResult, Project, Property, Requirements
from src.utils import format_egp, normalize_text


NOVA_SYSTEM_PROMPT = """You are Ask NOVA AI, a concise bilingual property advisor.
Use only verified company knowledge and values returned by the application's property/project tools.
Never invent prices, availability, discounts, payment plans, delivery dates, or legal terms.
If a fact is unavailable, say that a NOVA sales advisor needs to confirm it.
Reply in Arabic by default. Reply in English only when the customer's message is clearly English.
Property selection and ranking must remain deterministic in Python.
"""


RequirementExtractor = Callable[..., Requirements]


@dataclass(frozen=True)
class NovaContext:
    current_property_id: str | None = None
    current_project_id: str | None = None
    compared_property_ids: tuple[str, ...] = ()
    result_property_ids: tuple[str, ...] = ()
    result_project_ids: tuple[str, ...] = ()
    requirements: Requirements = field(default_factory=Requirements)


@dataclass(frozen=True)
class NovaAnswer:
    text: str
    intent: str
    properties: tuple[Property, ...] = ()
    projects: tuple[Project, ...] = ()
    requirements: Requirements | None = None
    match_results: tuple[MatchResult, ...] = ()
    used_relaxation: bool = False


@dataclass(frozen=True)
class NovaRoute:
    intent: str
    subtopic: str | None = None
    property_id: str | None = None
    project_id: str | None = None
    needs_clarification: bool = False


def _normalized(value: str) -> str:
    return normalize_text(value).replace("\u0654", "").replace("\u0655", "")


def _contains_any(query: str, terms: Iterable[str]) -> bool:
    normalized = _normalized(query)
    return any(_normalized(term) in normalized for term in terms)


PROPERTY_TYPE_GROUPS = {
    "shop": {
        "shop",
        "retail",
        "retail unit",
        "commercial retail",
        "commercial",
        "محل",
        "محلات",
    },
    "office": {
        "office",
        "administrative",
        "administrative office",
        "commercial office",
        "مكتب",
        "اداري",
    },
    "clinic": {"clinic", "medical clinic", "عياده", "عيادة"},
    "commercial": {
        "shop",
        "retail",
        "retail unit",
        "commercial retail",
        "commercial",
        "office",
        "administrative",
        "administrative office",
        "commercial office",
        "clinic",
        "medical clinic",
        "محل",
        "مكتب",
        "اداري",
        "عياده",
        "تجاري",
    },
}


def _same_normalized_text(expected: str, actual: str) -> bool:
    left, right = _normalized(expected), _normalized(actual)
    return left in right or right in left


def _property_type_matches(requested: str, actual: str) -> bool:
    requested_normalized = _normalized(requested)
    actual_normalized = _normalized(actual)
    family = PROPERTY_TYPE_GROUPS.get(requested_normalized)
    if family is None:
        return _same_normalized_text(requested, actual)
    return actual_normalized in {_normalized(value) for value in family}


def get_property_by_id(
    property_id: str | None,
    properties: Iterable[Property],
) -> Property | None:
    if not property_id:
        return None
    wanted = _normalized(property_id)
    return next(
        (item for item in properties if _normalized(item.property_id) == wanted),
        None,
    )


def get_project_by_id(
    project_id: str | None,
    projects: Iterable[Project],
) -> Project | None:
    if not project_id:
        return None
    wanted = _normalized(project_id)
    return next(
        (item for item in projects if _normalized(item.project_id) == wanted),
        None,
    )


def _mentioned_properties(query: str, properties: Iterable[Property]) -> list[Property]:
    normalized = _normalized(query)
    matches: list[Property] = []
    for item in properties:
        if (
            _normalized(item.property_id) in normalized.split()
            or _normalized(item.title) in normalized
        ):
            matches.append(item)
    return matches


def search_projects(query: str, projects: Iterable[Project]) -> list[Project]:
    normalized = _normalized(query)
    exact: list[Project] = []
    token_matches: list[Project] = []
    for project in projects:
        project_name = _normalized(project.project_name)
        project_id = _normalized(project.project_id)
        if project_id in normalized.split() or project_name in normalized:
            exact.append(project)
            continue
        distinctive = project_name.split()[0] if project_name else ""
        if distinctive and distinctive in normalized.split():
            token_matches.append(project)
    return exact or token_matches


def _reset_requested(query: str) -> bool:
    return _contains_any(
        query,
        (
            "new search",
            "start over",
            "clear requirements",
            "different search",
            "بحث جديد",
            "طلب جديد",
            "ابدأ من جديد",
        ),
    )


def search_nova_properties(
    query: str,
    properties: Iterable[Property],
    *,
    existing: Requirements | None = None,
    requirement_extractor: RequirementExtractor = extract_requirements,
    limit: int = 3,
) -> tuple[Requirements, list[MatchResult], bool]:
    inventory = list(properties)
    locations = sorted({item.location for item in inventory if item.location})
    requirements = requirement_extractor(
        query,
        known_locations=locations,
        existing=None if _reset_requested(query) else existing,
    )
    available = available_properties(inventory)
    if requirements.property_type:
        compatible = [
            item
            for item in available
            if _property_type_matches(requirements.property_type, item.property_type)
        ]
        if not compatible:
            return requirements, [], False
        if not any(
            _same_normalized_text(requirements.property_type, item.property_type)
            for item in compatible
        ):
            matches, used_relaxation = search_properties(
                compatible,
                requirements.with_value(property_type=None),
                limit=limit,
            )
            return requirements, matches, used_relaxation
    matches, used_relaxation = search_properties(inventory, requirements, limit=limit)
    return requirements, matches, used_relaxation


def _property_fact_topic(query: str) -> str | None:
    topics = (
        ("unsupported", ("discount", "offer", "legal", "contract", "خصم", "عرض", "قانون", "عقد")),
        ("down_payment", ("down payment", "deposit", "مقدم", "دفعة اولى", "دفعة أولى")),
        ("installment", ("installment", "monthly payment", "قسط", "تقسيط")),
        ("price", ("price", "total price", "سعر", "الثمن")),
        ("availability", ("available", "availability", "status", "متاح", "التوافر", "الحالة")),
        ("delivery", ("delivery", "handover", "استلام", "تسليم")),
        ("finishing", ("finishing", "finished", "تشطيب")),
        ("area", ("area", "space", "square meter", "مساحة", "متر")),
        ("bedrooms", ("bedroom", "bedrooms", "غرف", "غرفة نوم")),
        ("bathrooms", ("bathroom", "bathrooms", "حمام", "حمامات")),
        ("location", ("where", "location", "located", "فين", "موقع")),
        ("project", ("which project", "project name", "مشروع ايه", "اسم المشروع")),
        ("amenities", ("amenities", "facilities", "services", "خدمات", "مرافق")),
        ("overview", ("tell me more", "details", "more about", "تفاصيل", "اعرف اكتر", "أعرف أكتر")),
    )
    return next((topic for topic, terms in topics if _contains_any(query, terms)), None)


def _project_question_supported(query: str) -> bool:
    return _contains_any(
        query,
        (
            "amenit",
            "facility",
            "clubhouse",
            "delivery",
            "handover",
            "maintenance",
            "reservation",
            "developer",
            "where",
            "location",
            "tell me more",
            "about this project",
            "مرافق",
            "خدمات",
            "نادي",
            "استلام",
            "تسليم",
            "صيانة",
            "حجز",
            "المطور",
            "فين",
            "تفاصيل",
        ),
    )


def _money(value: float, *, arabic: bool) -> str:
    return format_egp_ar(value) if arabic else format_egp(value)


def answer_property_question(
    query: str,
    property_: Property,
    project: Project | None,
    *,
    arabic: bool,
) -> str:
    topic = _property_fact_topic(query) or "overview"
    if topic == "unsupported":
        return unconfirmed_answer(arabic=arabic)
    if topic == "down_payment":
        if property_.down_payment <= 0:
            return unconfirmed_answer(arabic=arabic)
        return (
            f"المقدم المسجل للوحدة {property_.property_id} هو {_money(property_.down_payment, arabic=True)}."
            if arabic
            else f"The listed down payment for {property_.property_id} is {_money(property_.down_payment, arabic=False)}."
        )
    if topic == "installment":
        if property_.installment_amount <= 0 or property_.installment_years <= 0:
            return unconfirmed_answer(arabic=arabic)
        if arabic:
            return (
                f"القسط المعلن للوحدة {property_.property_id} هو "
                f"{format_egp_ar(property_.installment_amount)} / {frequency_ar(property_.installment_frequency)} "
                f"لمدة {format_years_ar(property_.installment_years)}."
            )
        return (
            f"The listed installment for {property_.property_id} is "
            f"{format_egp(property_.installment_amount)} per {property_.installment_frequency.lower()} "
            f"for {property_.installment_years:g} years."
        )
    if topic == "price":
        if property_.price <= 0:
            return unconfirmed_answer(arabic=arabic)
        return (
            f"السعر المسجل للوحدة {property_.property_id} هو {format_egp_ar(property_.price)}."
            if arabic
            else f"The listed price for {property_.property_id} is {format_egp(property_.price)}."
        )
    if topic == "availability":
        return (
            f"الحالة الحالية المسجلة للوحدة {property_.property_id}: {status_ar(property_.status)}."
            if arabic
            else f"The current listed status for {property_.property_id} is {property_.status}."
        )
    if topic == "delivery":
        if not property_.delivery_date:
            return unconfirmed_answer(arabic=arabic)
        return (
            f"موعد الاستلام المسجل للوحدة {property_.property_id}: {delivery_ar(property_.delivery_date)}."
            if arabic
            else f"The listed delivery for {property_.property_id} is {property_.delivery_date}."
        )
    if topic == "finishing":
        if not property_.finishing:
            return unconfirmed_answer(arabic=arabic)
        return (
            f"تشطيب الوحدة {property_.property_id}: {finishing_ar(property_.finishing)}."
            if arabic
            else f"The listed finishing for {property_.property_id} is {property_.finishing}."
        )
    if topic == "area":
        return (
            f"مساحة الوحدة {property_.property_id} هي {format_area_ar(property_.area_m2)}."
            if arabic
            else f"{property_.property_id} has a listed area of {property_.area_m2:g} m²."
        )
    if topic == "bedrooms":
        return (
            f"الوحدة {property_.property_id} فيها {property_.bedrooms} غرف نوم."
            if arabic
            else f"{property_.property_id} has {property_.bedrooms} bedrooms."
        )
    if topic == "bathrooms":
        return (
            f"الوحدة {property_.property_id} فيها {property_.bathrooms} حمام."
            if arabic
            else f"{property_.property_id} has {property_.bathrooms} bathrooms."
        )
    if topic == "location":
        return (
            f"الوحدة {property_.property_id} موجودة في {property_.location}."
            if arabic
            else f"{property_.property_id} is listed in {property_.location}."
        )
    if topic == "project":
        if not project:
            return unconfirmed_answer(arabic=arabic)
        return (
            f"الوحدة {property_.property_id} ضمن مشروع {project.project_name}."
            if arabic
            else f"{property_.property_id} is part of {project.project_name}."
        )
    if topic == "amenities":
        if not project or not project.amenities:
            return unconfirmed_answer(arabic=arabic)
        listed = "، ".join(project.amenities[:5]) if arabic else ", ".join(project.amenities[:5])
        return (
            f"الخدمات المسجلة في مشروع {project.project_name}: {listed}."
            if arabic
            else f"The project-level amenities listed for {project.project_name} are: {listed}."
        )
    if arabic:
        return (
            f"{property_.title} ({property_.property_id}) في {property_.location}: "
            f"{property_type_ar(property_.property_type)}، {property_.bedrooms} غرف، "
            f"مساحة {format_area_ar(property_.area_m2)}، والسعر المسجل {format_egp_ar(property_.price)}."
        )
    return (
        f"{property_.title} ({property_.property_id}) is a {property_.bedrooms}-bedroom "
        f"{property_.property_type.lower()} in {property_.location}, with {property_.area_m2:g} m² "
        f"and a listed price of {format_egp(property_.price)}."
    )


def _is_project_list_question(query: str) -> bool:
    return _contains_any(
        query,
        (
            "what projects do you have",
            "what projects",
            "which projects",
            "projects do you",
            "your projects",
            "list projects",
            "current projects",
            "المشاريع الموجودة",
            "مشاريعكم",
            "عندكم مشاريع ايه",
            "ما هي مشاريعكم",
            "ايه المشاريع المتاحة",
            "إيه المشاريع المتاحة",
            "وريني المشاريع",
            "المشاريع عندكم",
            "مشاريعكم فين",
            "المشاريع الموجودة في",
            "other projects",
            "المشاريع التانية",
            "المشاريع الأخرى",
            "مشاريع تانية",
        ),
    )


def _asks_for_other_projects(query: str) -> bool:
    return _contains_any(
        query,
        (
            "other projects",
            "another project",
            "المشاريع التانية",
            "المشاريع الأخرى",
            "مشاريع تانية",
        ),
    )


def _is_project_recommendation_question(query: str) -> bool:
    return _contains_any(
        query,
        (
            "best project",
            "best projects",
            "recommend a project",
            "which project is suitable",
            "which project fits",
            "افضل مشروع",
            "أفضل مشروع",
            "افضل المشاريع",
            "أفضل المشاريع",
            "ترشحلي انهي مشروع",
            "ترشحلي أنهي مشروع",
            "رشحلي مشروع",
            "انهي مشروع مناسب",
            "أنهي مشروع مناسب",
            "انهي مشروع فيه اقل مقدم",
            "أنهي مشروع فيه أقل مقدم",
        ),
    )


def _is_comparison_question(query: str) -> bool:
    return _contains_any(
        query,
        (
            "compare",
            "which one",
            "lowest down payment",
            "cheapest",
            "largest",
            "best value",
            "which is best",
            "قارن",
            "انهي واحد",
            "أنهي واحد",
            "اقل مقدم",
            "أقل مقدم",
            "ارخص",
            "أرخص",
            "اكبر مساحة",
            "أكبر مساحة",
        ),
    )


def _is_inventory_availability_question(query: str) -> bool:
    availability_cues = (
        "do you have",
        "any available",
        "is there",
        "are there",
        "available",
        "هل في",
        "هل فيه",
        "فيه",
        "في وحدات",
        "عندكم",
        "متاح",
        "متاحة",
    )
    inventory_cues = (
        "property",
        "properties",
        "unit",
        "units",
        "apartment",
        "studio",
        "shop",
        "retail",
        "office",
        "clinic",
        "commercial",
        "ready to move",
        "under",
        "شقة",
        "شقق",
        "وحدة",
        "وحدات",
        "محل",
        "محلات",
        "مكتب",
        "مكاتب",
        "اداري",
        "إداري",
        "عيادة",
        "تجاري",
        "جاهز",
        "استلام",
        "اقل من",
        "أقل من",
    )
    return _contains_any(query, availability_cues) and _contains_any(query, inventory_cues)


def _is_property_search(query: str) -> bool:
    return _contains_any(
        query,
        (
            "find me",
            "show me",
            "looking for",
            "i need",
            "i want",
            "do you have",
            "property",
            "properties",
            "unit",
            "units",
            "apartment",
            "studio",
            "villa",
            "townhouse",
            "duplex",
            "chalet",
            "bedroom",
            "under",
            "budget",
            "ready to move",
            "down payment",
            "installment",
            "shop",
            "retail",
            "office",
            "clinic",
            "commercial",
            "عايز",
            "عاوزه",
            "عاوز",
            "وريني",
            "دورلي",
            "شقة",
            "وحدة",
            "وحدات",
            "فيلا",
            "تاون هاوس",
            "شاليه",
            "غرف",
            "ميزانية",
            "جاهز",
            "استلام",
            "مقدم",
            "قسط",
            "عندي",
            "معايا",
            "ترشحلي",
            "رشحلي",
            "محل",
            "محلات",
            "مكتب",
            "مكاتب",
            "اداري",
            "إداري",
            "عيادة",
            "تجاري",
        ),
    )


def _has_search_action(query: str) -> bool:
    return _contains_any(
        query,
        (
            "find me",
            "show me",
            "looking for",
            "i need",
            "i want",
            "عايز",
            "عاوزه",
            "عاوز",
            "وريني",
            "دورلي",
            "ترشحلي",
            "رشحلي",
        ),
    )


def _has_property_reference(query: str) -> bool:
    return _contains_any(
        query,
        (
            "this unit",
            "this property",
            "selected unit",
            "الوحدة دي",
            "الوحده دي",
            "الوحدة ده",
            "العقار ده",
        ),
    )


def _has_project_reference(query: str) -> bool:
    return _contains_any(
        query,
        (
            "this project",
            "the project",
            "المشروع ده",
            "المشروع دا",
            "المشروع التاني",
            "المشروع الثاني",
            "المشروع الاول",
            "المشروع الأول",
            "المشروع الثالث",
        ),
    )


def _asks_for_specific_value(query: str) -> bool:
    return _contains_any(
        query,
        (
            "how much",
            "what's the",
            "what is the listed",
            "كام",
            "قد ايه",
            "قد إيه",
            "when is",
            "امتى",
            "إمتى",
        ),
    )


def _result_property_reference(
    query: str,
    properties: list[Property],
    context: NovaContext,
) -> Property | None:
    ordinal_terms = (
        (0, ("the first", "first one", "الأولى", "الاولى", "أول واحدة", "اول وحده")),
        (1, ("the second", "second one", "الثانية", "التانية", "الثانيه")),
        (2, ("the third", "third one", "الثالثة", "التالتة", "الثالثه")),
    )
    for index, terms in ordinal_terms:
        if _contains_any(query, terms) and index < len(context.result_property_ids):
            return get_property_by_id(context.result_property_ids[index], properties)
    return None


def _result_project_reference(
    query: str,
    projects: list[Project],
    context: NovaContext,
) -> Project | None:
    ordinal_terms = (
        (0, ("the first project", "first project", "المشروع الأول", "المشروع الاول")),
        (1, ("the second project", "second project", "المشروع الثاني", "المشروع التاني")),
        (2, ("the third project", "third project", "المشروع الثالث", "المشروع التالت")),
    )
    for index, terms in ordinal_terms:
        if _contains_any(query, terms) and index < len(context.result_project_ids):
            return get_project_by_id(context.result_project_ids[index], projects)
    return None


def _context_project_id(
    context: NovaContext,
    properties: list[Property],
) -> str | None:
    """Resolve one grounded project from the active NOVA result context."""
    if context.current_project_id:
        return context.current_project_id
    if len(context.result_project_ids) == 1:
        return context.result_project_ids[0]
    if len(context.result_property_ids) == 1:
        property_ = get_property_by_id(context.result_property_ids[0], properties)
        return property_.project_id if property_ is not None else None
    return None


def _is_explicit_refinement(query: str) -> bool:
    return _contains_any(
        query,
        (
            "only",
            "also",
            "instead",
            "same search",
            "بس",
            "كمان",
            "وخليها",
            "خليها",
            "نفس البحث",
        ),
    )


def _is_ambiguous_preference_question(query: str) -> bool:
    return _contains_any(
        query,
        (
            "what is best",
            "which is better",
            "ايه الافضل",
            "إيه الأفضل",
            "انهي افضل",
            "أنهي أفضل",
        ),
    )


def _is_general_real_estate_question(query: str) -> bool:
    return _contains_any(
        query,
        (
            "what is a",
            "what does",
            "explain",
            "difference between",
            "يعني ايه",
            "يعني إيه",
            "ايه الفرق",
            "إيه الفرق",
        ),
    )


def _comparison_candidates(
    query: str,
    properties: list[Property],
    context: NovaContext,
) -> list[Property]:
    explicit = _mentioned_properties(query, properties)
    if explicit:
        return explicit
    if _contains_any(query, ("same project", "نفس المشروع")):
        project_id = _context_project_id(context, properties)
        if project_id:
            return [
                item
                for item in available_properties(properties)
                if item.project_id == project_id
            ]
    ids = context.compared_property_ids or context.result_property_ids
    candidates = [
        item
        for property_id in ids
        if (item := get_property_by_id(property_id, properties)) is not None
    ]
    if candidates:
        return candidates
    available = available_properties(properties)
    if context.current_project_id:
        available = [
            item for item in available if item.project_id == context.current_project_id
        ]
    return available


def _answer_comparison(
    query: str,
    properties: list[Property],
    context: NovaContext,
    *,
    arabic: bool,
) -> NovaAnswer:
    candidates = _comparison_candidates(query, properties, context)
    if not candidates:
        return NovaAnswer(
            text=(
                "مفيش وحدات متاحة أقدر أقارن بينها حاليًا."
                if arabic
                else "There are no available units to compare right now."
            ),
            intent="comparison",
        )
    if _contains_any(query, ("lowest down payment", "اقل مقدم", "أقل مقدم")):
        chosen = min(candidates, key=lambda item: item.down_payment)
        text = (
            f"أقل مقدم مسجل هو {format_egp_ar(chosen.down_payment)} للوحدة "
            f"{chosen.property_id} — {chosen.title}."
            if arabic
            else f"The lowest listed down payment is {format_egp(chosen.down_payment)} for "
            f"{chosen.property_id} — {chosen.title}."
        )
        return NovaAnswer(text=text, intent="comparison", properties=(chosen,))
    if _contains_any(query, ("cheapest", "ارخص", "أرخص")):
        chosen = min(candidates, key=lambda item: item.price)
        text = (
            f"أقل سعر مسجل هو {format_egp_ar(chosen.price)} للوحدة {chosen.property_id} — {chosen.title}."
            if arabic
            else f"The lowest listed price is {format_egp(chosen.price)} for {chosen.property_id} — {chosen.title}."
        )
        return NovaAnswer(text=text, intent="comparison", properties=(chosen,))
    if _contains_any(query, ("largest", "اكبر مساحة", "أكبر مساحة")):
        chosen = max(candidates, key=lambda item: item.area_m2)
        text = (
            f"أكبر مساحة مسجلة هي {format_area_ar(chosen.area_m2)} للوحدة {chosen.property_id} — {chosen.title}."
            if arabic
            else f"The largest listed area is {chosen.area_m2:g} m² for {chosen.property_id} — {chosen.title}."
        )
        return NovaAnswer(text=text, intent="comparison", properties=(chosen,))
    selected = candidates[:3]
    if len(selected) < 2:
        return NovaAnswer(
            text=(
                "اختار وحدتين على الأقل علشان أعمل مقارنة مبنية على البيانات المسجلة."
                if arabic
                else "Select at least two properties for a grounded comparison."
            ),
            intent="comparison",
            properties=tuple(selected),
        )
    return NovaAnswer(
        text=(comparison_summary_ar(selected) if arabic else comparison_summary(selected)),
        intent="comparison",
        properties=tuple(selected),
    )


def route_nova_message(
    query: str,
    context: NovaContext | None = None,
    *,
    properties: Iterable[Property] = (),
    projects: Iterable[Project] = (),
) -> NovaRoute:
    """Classify a message before any knowledge source or search state is used."""
    cleaned = " ".join(query.split())
    context = context or NovaContext()
    inventory = list(properties)
    project_list = list(projects)
    property_topic = _property_fact_topic(cleaned)
    company_subtopic = company_topic(cleaned)
    policy_subtopic = policy_topic(cleaned)
    mentioned_property = next(iter(_mentioned_properties(cleaned, inventory)), None)
    ordinal_property = _result_property_reference(cleaned, inventory, context)
    mentioned_project = next(iter(search_projects(cleaned, project_list)), None)
    ordinal_project = _result_project_reference(cleaned, project_list, context)

    if company_subtopic:
        return NovaRoute("company_info", subtopic=company_subtopic)

    if _is_project_recommendation_question(cleaned):
        return NovaRoute("project_recommendation")

    if _is_project_list_question(cleaned):
        return NovaRoute("project_list")

    resolved_property = mentioned_property or ordinal_property
    if resolved_property and property_topic:
        return NovaRoute(
            "property_details",
            subtopic=property_topic,
            property_id=resolved_property.property_id,
        )

    if (
        context.current_property_id
        and property_topic
        and not _is_comparison_question(cleaned)
        and not _has_search_action(cleaned)
    ):
        return NovaRoute(
            "property_details",
            subtopic=property_topic,
            property_id=context.current_property_id,
        )

    project = mentioned_project or ordinal_project
    if project is None and _has_project_reference(cleaned):
        inferred_project_id = _context_project_id(context, inventory)
        if inferred_project_id:
            project = get_project_by_id(inferred_project_id, project_list)
    if project is None and context.current_project_id and (
        _has_project_reference(cleaned)
        or (property_topic and not context.current_property_id)
        or _project_question_supported(cleaned)
    ):
        project = get_project_by_id(context.current_project_id, project_list)

    if policy_subtopic:
        if project is not None:
            return NovaRoute(
                "project_details",
                subtopic=policy_subtopic,
                project_id=project.project_id,
            )
        return NovaRoute("company_policy", subtopic=policy_subtopic)

    if project is not None and not _is_comparison_question(cleaned) and (
        mentioned_project
        or _has_project_reference(cleaned)
        or is_project_inventory_question(cleaned)
        or _project_question_supported(cleaned)
    ):
        return NovaRoute(
            "project_details",
            subtopic=(
                property_topic
                or ("inventory" if is_project_inventory_question(cleaned) else "details")
            ),
            project_id=project.project_id,
        )

    if _has_project_reference(cleaned) and (
        property_topic or _project_question_supported(cleaned)
    ):
        return NovaRoute(
            "project_details",
            subtopic=property_topic or "details",
            needs_clarification=True,
        )

    if _is_comparison_question(cleaned) and not _has_search_action(cleaned):
        return NovaRoute("comparison")

    if _is_ambiguous_preference_question(cleaned):
        return NovaRoute("clarification_required", subtopic="comparison_basis")

    if property_topic and (
        _has_property_reference(cleaned) or _asks_for_specific_value(cleaned)
    ):
        return NovaRoute(
            "property_details",
            subtopic=property_topic,
            needs_clarification=True,
        )

    if _has_search_action(cleaned):
        return NovaRoute("property_search")

    if _is_inventory_availability_question(cleaned):
        return NovaRoute("inventory_availability")

    if _is_general_real_estate_question(cleaned):
        return NovaRoute("general_real_estate", subtopic=property_topic)

    if _is_property_search(cleaned):
        return NovaRoute("property_search")

    if context.current_project_id and (
        _has_project_reference(cleaned) or _project_question_supported(cleaned)
    ):
        return NovaRoute(
            "project_details",
            subtopic="details",
            project_id=context.current_project_id,
        )

    return NovaRoute("unknown")


def _answer_general_real_estate(topic: str | None, *, arabic: bool) -> str:
    if topic == "down_payment":
        return (
            "المقدم هو الجزء اللي بيتدفع في بداية شراء الوحدة، وباقي السعر ممكن يتوزع حسب نظام السداد المسجل للوحدة."
            if arabic
            else "A down payment is the amount paid at the start of a property purchase; the remaining balance follows the unit's listed payment plan."
        )
    if topic == "installment":
        return (
            "القسط هو دفعة دورية من باقي سعر الوحدة، وقيمته ومدته بتختلف حسب نظام السداد المسجل لكل وحدة."
            if arabic
            else "An installment is a recurring payment toward the remaining property price; its amount and duration depend on the unit's listed plan."
        )
    return (
        "ممكن توضحلي الموضوع العقاري اللي حابب تعرف عنه أكتر؟"
        if arabic
        else "Which real-estate topic would you like me to explain?"
    )


def _requirements_have_criteria(requirements: Requirements) -> bool:
    return any(
        value not in (None, "", (), [])
        for value in requirements.as_dict().values()
    )


def _availability_type_label(requirements: Requirements, *, arabic: bool) -> str:
    normalized = _normalized(requirements.property_type or "")
    if arabic:
        return {
            "apartment": "شقق",
            "studio": "استوديوهات",
            "shop": "محلات",
            "office": "مكاتب إدارية",
            "clinic": "عيادات",
            "commercial": "وحدات تجارية",
        }.get(normalized, "وحدات")
    return {
        "apartment": "apartments",
        "studio": "studios",
        "shop": "shops",
        "office": "offices",
        "clinic": "clinics",
        "commercial": "commercial units",
    }.get(normalized, "units")


def _availability_count_phrase(
    requirements: Requirements,
    count: int,
    *,
    arabic: bool,
) -> str:
    if not arabic:
        return f"{count} {_availability_type_label(requirements, arabic=False)}"
    normalized = _normalized(requirements.property_type or "")
    if count == 1:
        singular = {
            "apartment": "شقة واحدة",
            "studio": "استوديو واحد",
            "shop": "محل واحد",
            "office": "مكتب إداري واحد",
            "clinic": "عيادة واحدة",
            "commercial": "وحدة تجارية واحدة",
        }.get(normalized, "وحدة واحدة")
        return singular
    return f"{count} {_availability_type_label(requirements, arabic=True)}"


def _inventory_availability(
    query: str,
    properties: list[Property],
    *,
    requirement_extractor: RequirementExtractor,
    arabic: bool,
) -> NovaAnswer:
    locations = sorted({item.location for item in properties if item.location})
    requirements = requirement_extractor(
        query,
        known_locations=locations,
        existing=None,
    )
    candidates = available_properties(properties)
    if requirements.property_type:
        candidates = [
            item
            for item in candidates
            if _property_type_matches(requirements.property_type, item.property_type)
        ]
    non_type_requirements = requirements.with_value(property_type=None)
    exact = [
        item for item in candidates if strict_match(item, non_type_requirements)
    ]
    label = _availability_type_label(requirements, arabic=arabic)
    if not exact:
        text = (
            f"حاليًا مفيش {label} متاحة مطابقة لطلبك في الوحدات المسجلة عندنا."
            if arabic
            else f"There are currently no available {label} matching that request in the listed inventory."
        )
        return NovaAnswer(
            text=text,
            intent="inventory_availability",
            requirements=requirements,
        )
    ranked, _ = search_properties(exact, non_type_requirements, limit=3)
    count_phrase = _availability_count_phrase(
        requirements,
        len(exact),
        arabic=arabic,
    )
    text = (
        f"أيوه، المتاح حاليًا في المخزون المسجل: {count_phrase}. "
        "تحب أرتبهملك حسب السعر ولا المقدم؟"
        if arabic
        else f"Yes, there are {count_phrase} available in the listed inventory. Would you like them ordered by price or down payment?"
    )
    return NovaAnswer(
        text=text,
        intent="inventory_availability",
        properties=tuple(result.property for result in ranked),
        requirements=requirements,
        match_results=tuple(ranked),
    )


def _projects_for_list_query(query: str, projects: list[Project]) -> list[Project]:
    locations = sorted({item.location for item in projects if item.location})
    requested_location = heuristic_extract(query, locations).location
    if not requested_location:
        return projects
    return [
        project
        for project in projects
        if _same_normalized_text(requested_location, project.location)
    ]


def _project_metric_order(
    query: str,
    projects: list[Project],
    properties: list[Property],
) -> list[Project] | None:
    available = available_properties(properties)
    units_by_project = {
        project.project_id: [
            item for item in available if item.project_id == project.project_id
        ]
        for project in projects
    }
    candidates = [project for project in projects if units_by_project[project.project_id]]
    if _contains_any(query, ("lowest down payment", "اقل مقدم", "أقل مقدم")):
        return sorted(
            candidates,
            key=lambda project: min(
                item.down_payment for item in units_by_project[project.project_id]
            ),
        )
    if _contains_any(query, ("price", "cheapest", "السعر", "ارخص", "أرخص")):
        return sorted(
            candidates,
            key=lambda project: min(
                item.price for item in units_by_project[project.project_id]
            ),
        )
    if _contains_any(query, ("ready to move", "ready", "جاهز", "استلام فوري")):
        return sorted(
            candidates,
            key=lambda project: -sum(
                1
                for item in units_by_project[project.project_id]
                if _contains_any(item.delivery_date, ("ready", "immediate", "جاهز"))
            ),
        )
    return None


def _project_recommendation(
    query: str,
    projects: list[Project],
    properties: list[Property],
    *,
    requirement_extractor: RequirementExtractor,
    arabic: bool,
) -> NovaAnswer:
    deterministic_order = _project_metric_order(query, projects, properties)
    evidence = heuristic_extract(
        query,
        sorted({item.location for item in properties if item.location}),
    )
    if deterministic_order is None and not _requirements_have_criteria(evidence):
        return NovaAnswer(
            text=(
                "تحب أرتب المشاريع حسب السعر، أقل مقدم، ولا الجاهزية للاستلام؟"
                if arabic
                else "Would you like the projects ordered by price, lowest down payment, or ready-to-move availability?"
            ),
            intent="project_recommendation",
        )

    requirements, matches, _ = search_nova_properties(
        query,
        properties,
        existing=None,
        requirement_extractor=requirement_extractor,
        limit=max(1, len(available_properties(properties))),
    )
    if deterministic_order is not None and not _requirements_have_criteria(evidence):
        ordered_projects = deterministic_order
    else:
        project_by_id = {project.project_id: project for project in projects}
        ordered_projects = []
        for result in matches:
            project = project_by_id.get(result.property.project_id)
            if project is not None and project not in ordered_projects:
                ordered_projects.append(project)
    if not ordered_projects:
        return NovaAnswer(
            text=(
                "ملقتش مشروعات فيها وحدات متاحة مطابقة للمعايير دي حاليًا."
                if arabic
                else "I couldn't find projects with available units matching those criteria."
            ),
            intent="project_recommendation",
            requirements=requirements,
        )
    selected = ordered_projects[:3]
    names = "، ".join(project.project_name for project in selected)
    return NovaAnswer(
        text=(
            f"بناءً على الوحدات المتاحة والمعايير اللي حددتها، أقرب المشروعات هي: {names}."
            if arabic
            else f"Based on available units and your stated criteria, the closest projects are: {names}."
        ),
        intent="project_recommendation",
        projects=tuple(selected),
        requirements=requirements,
    )


def _answer_project_financial_fact(
    topic: str,
    project: Project,
    properties: list[Property],
    *,
    arabic: bool,
) -> NovaAnswer:
    units = [
        item
        for item in available_properties(properties)
        if item.project_id == project.project_id
    ]
    if topic == "down_payment":
        units = [item for item in units if item.down_payment > 0]
        value = "down_payment"
        arabic_label = "المقدم"
        english_label = "down payment"
    elif topic == "price":
        units = [item for item in units if item.price > 0]
        value = "price"
        arabic_label = "السعر"
        english_label = "price"
    else:
        return NovaAnswer(
            text=(
                "التفصيلة دي بتختلف حسب الوحدة. تقصد أنهي وحدة في المشروع؟"
                if arabic
                else "That detail varies by unit. Which unit in the project do you mean?"
            ),
            intent="clarification_required",
            projects=(project,),
        )
    if not units:
        return NovaAnswer(
            text=unconfirmed_answer(arabic=arabic),
            intent="project_details",
            projects=(project,),
        )
    ordered = sorted(units, key=lambda item: getattr(item, value))
    low = getattr(ordered[0], value)
    high = getattr(ordered[-1], value)
    if arabic:
        range_text = (
            format_egp_ar(low)
            if low == high
            else f"من {format_egp_ar(low)} لحد {format_egp_ar(high)}"
        )
        text = f"{arabic_label} للوحدات المتاحة في {project.project_name} بيتراوح {range_text}."
    else:
        range_text = (
            format_egp(low)
            if low == high
            else f"from {format_egp(low)} to {format_egp(high)}"
        )
        text = f"The listed {english_label} for available units in {project.project_name} ranges {range_text}."
    return NovaAnswer(
        text=text,
        intent="project_details",
        properties=tuple(ordered[:3]),
        projects=(project,),
    )


def answer_nova_query(
    query: str,
    properties: Iterable[Property],
    projects: Iterable[Project],
    knowledge: CompanyKnowledge,
    *,
    context: NovaContext | None = None,
    requirement_extractor: RequirementExtractor = extract_requirements,
) -> NovaAnswer:
    """Route a customer question to grounded application tools and data."""
    cleaned = " ".join(query.split())
    if not cleaned:
        raise ValueError("A message is required.")
    context = context or NovaContext()
    inventory = list(properties)
    project_list = list(projects)
    project_by_id = {item.project_id: item for item in project_list}
    arabic = use_arabic_response(cleaned)
    route = route_nova_message(
        cleaned,
        context,
        properties=inventory,
        projects=project_list,
    )

    if route.intent == "company_info" and route.subtopic:
        return NovaAnswer(
            text=answer_company_topic(route.subtopic, knowledge, arabic=arabic),
            intent="company_info",
        )

    if route.intent == "company_policy" and route.subtopic:
        return NovaAnswer(
            text=answer_policy_topic(route.subtopic, knowledge, arabic=arabic),
            intent="company_policy",
        )

    if route.intent == "project_list":
        selected_projects = _projects_for_list_query(cleaned, project_list)
        if _asks_for_other_projects(cleaned):
            active_project_id = _context_project_id(context, inventory)
            if active_project_id:
                selected_projects = [
                    item
                    for item in selected_projects
                    if item.project_id != active_project_id
                ]
        if not selected_projects:
            return NovaAnswer(
                text=(
                    "مفيش مشروعات مسجلة مطابقة للمكان المطلوب حاليًا."
                    if arabic
                    else "There are no listed projects matching that location right now."
                ),
                intent="project_list",
            )
        include_locations = _contains_any(cleaned, ("where", "فين", "location"))
        names = "، ".join(
            (
                f"{item.project_name} ({item.location})"
                if include_locations
                else item.project_name
            )
            for item in selected_projects
        )
        text = (
            f"المشروعات المسجلة حاليًا في NOVA هي: {names}."
            if arabic
            else f"The projects currently listed in NOVA are: {names}."
        )
        return NovaAnswer(
            text=text,
            intent="project_list",
            projects=tuple(selected_projects),
        )

    if route.intent == "project_recommendation":
        return _project_recommendation(
            cleaned,
            project_list,
            inventory,
            requirement_extractor=requirement_extractor,
            arabic=arabic,
        )

    if route.intent == "comparison":
        return _answer_comparison(cleaned, inventory, context, arabic=arabic)

    if route.intent == "clarification_required":
        return NovaAnswer(
            text=(
                "تحب أقارن حسب السعر، المقدم، ولا الاستلام؟"
                if arabic
                else "Would you like me to compare by price, down payment, or delivery?"
            ),
            intent="clarification_required",
        )

    if route.intent == "property_details":
        property_ = get_property_by_id(route.property_id, inventory)
        if route.needs_clarification or property_ is None:
            if route.subtopic == "down_payment":
                text = (
                    "تقصد مقدم أنهي وحدة أو مشروع؟"
                    if arabic
                    else "Which unit or project down payment do you mean?"
                )
            else:
                text = (
                    "تقصد أنهي وحدة أو مشروع؟"
                    if arabic
                    else "Which unit or project do you mean?"
                )
            return NovaAnswer(text=text, intent="clarification_required")
        project = project_by_id.get(property_.project_id)
        return NovaAnswer(
            text=answer_property_question(cleaned, property_, project, arabic=arabic),
            intent="property_details",
            properties=(property_,),
        )

    if route.intent == "project_details":
        project = get_project_by_id(route.project_id, project_list)
        if route.needs_clarification or project is None:
            return NovaAnswer(
                text=(
                    "تقصد أنهي مشروع؟"
                    if arabic
                    else "Which project do you mean?"
                ),
                intent="clarification_required",
            )
        if route.subtopic in {"down_payment", "price", "installment"}:
            return _answer_project_financial_fact(
                route.subtopic,
                project,
                inventory,
                arabic=arabic,
            )
        if route.subtopic == "inventory":
            text, matches = answer_project_inventory_question(
                cleaned,
                project,
                inventory,
                arabic=arabic,
            )
            return NovaAnswer(
                text=text,
                intent="inventory_availability",
                properties=tuple(matches[:3]),
                projects=(project,),
            )
        if route.subtopic in {
            "details",
            "overview",
            "reservation",
            "location",
            "delivery",
            "amenities",
        } and _project_question_supported(cleaned):
            return NovaAnswer(
                text=answer_project_question(cleaned, project, arabic=arabic),
                intent="project_details",
                projects=(project,),
            )
        return NovaAnswer(
            text=unconfirmed_answer(arabic=arabic),
            intent="project_details",
            projects=(project,),
        )

    if route.intent == "inventory_availability":
        return _inventory_availability(
            cleaned,
            inventory,
            requirement_extractor=requirement_extractor,
            arabic=arabic,
        )

    if route.intent == "property_search":
        requirements, matches, used_relaxation = search_nova_properties(
            cleaned,
            inventory,
            existing=(context.requirements if _is_explicit_refinement(cleaned) else None),
            requirement_extractor=requirement_extractor,
        )
        matched_properties = tuple(result.property for result in matches)
        if not matches:
            text = (
                "ملقتش وحدات متاحة مطابقة للطلب ده في المخزون الحالي."
                if arabic
                else "I couldn't find available properties matching that request in the current inventory."
            )
        elif used_relaxation:
            text = (
                "ملقتش تطابق كامل، فدي أقرب وحدات متاحة. أي اختلاف عن طلبك موضح في بيانات الترشيح."
                if arabic
                else "I found the closest available options rather than an exact match. Any relaxed preference remains disclosed by the recommendation data."
            )
        else:
            text = (
                f"لقيت {len(matches)} من أنسب الوحدات المتاحة حسب طلبك."
                if arabic
                else f"I found {len(matches)} of the strongest available matches for your request."
            )
        return NovaAnswer(
            text=text,
            intent="property_search",
            properties=matched_properties,
            requirements=requirements,
            match_results=tuple(matches),
            used_relaxation=used_relaxation,
        )

    if route.intent == "general_real_estate":
        return NovaAnswer(
            text=_answer_general_real_estate(route.subtopic, arabic=arabic),
            intent="general_real_estate",
        )

    return NovaAnswer(text=unconfirmed_answer(arabic=arabic), intent="unknown")
