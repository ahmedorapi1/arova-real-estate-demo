from __future__ import annotations

from typing import Iterable

from src.llm import heuristic_extract
from src.matching import available_properties, strict_match
from src.models import Project, Property
from src.i18n import format_egp_ar, project_list_ar, project_text_ar
from src.utils import format_egp, normalize_text


def find_project(query: str, projects: list[Project]) -> Project | None:
    normalized = normalize_text(query)
    for project in projects:
        if normalize_text(project.project_name) in normalized or normalize_text(project.project_id) in normalized:
            return project
    return None


def answer_project_question(query: str, project: Project, *, arabic: bool = False) -> str:
    """Grounded field retrieval; no detail can appear unless it exists in project data."""
    normalized = normalize_text(query)
    if any(key in normalized for key in ("amenit", "facility", "facilities", "مرافق", "خدمات")):
        if arabic:
            return f"الخدمات المسجلة في {project.project_name}: {project_list_ar(project.amenities)}."
        return f"{project.project_name} lists these amenities: {', '.join(project.amenities)}."
    if any(key in normalized for key in ("clubhouse", "club house", "كلوب هاوس", "نادي")):
        has_clubhouse = any("clubhouse" in normalize_text(item) for item in project.amenities)
        if has_clubhouse:
            matching = next(item for item in project.amenities if "clubhouse" in normalize_text(item))
            if arabic:
                return f"أيوه، بيانات المشروع بتوضح وجود {project_text_ar(matching)} في {project.project_name}."
            return f"Yes. The supplied project information lists a {matching.lower()} at {project.project_name}."
        if arabic:
            return f"البيانات المتاحة عن {project.project_name} مش مذكور فيها Clubhouse."
        return f"A clubhouse is not listed in the supplied information for {project.project_name}."
    if any(key in normalized for key in ("deliver", "handover", "استلام", "تسليم")):
        if arabic:
            return f"معلومات الاستلام في {project.project_name}: {project_text_ar(project.delivery_information)}"
        return f"Delivery information for {project.project_name}: {project.delivery_information}"
    if any(key in normalized for key in ("maintenance", "صيانه", "صيانة")):
        if arabic:
            return f"معلومات الصيانة: {project_text_ar(project.maintenance_information)}"
        return f"Maintenance information: {project.maintenance_information}"
    if any(key in normalized for key in ("reserv", "book", "حجز", "احجز")):
        if arabic:
            return f"معلومات الحجز: {project_text_ar(project.reservation_information)}"
        return f"Reservation information: {project.reservation_information}"
    if any(key in normalized for key in ("developer", "who built", "المطور")):
        if arabic:
            return f"المطور المسجل لمشروع {project.project_name} هو {project.developer}."
        return f"The listed developer for {project.project_name} is {project.developer}."
    if any(key in normalized for key in ("where", "location", "فين", "اين", "أين")):
        if arabic:
            return f"مشروع {project.project_name} موجود في {project.location}."
        return f"{project.project_name} is listed in {project.location}."
    if arabic:
        return (
            f"{project_text_ar(project.description)} المطور المسجل هو {project.developer}، والمشروع موجود في "
            f"{project.location}. تقدر تسألني عن الخدمات أو الاستلام أو الصيانة أو خطوات الحجز."
        )
    return (
        f"{project.description} The listed developer is {project.developer}, and the project is in "
        f"{project.location}. Ask me about its amenities, delivery, maintenance, or reservation process."
    )


STRONG_INVENTORY_QUESTION_TERMS = (
    "unit",
    "units",
    "listing",
    "listings",
    "do you have",
    "bedroom",
    "bedrooms",
    "studio",
    "apartment",
    "villa",
    "townhouse",
    "duplex",
    "chalet",
    "متاح",
    "متاحة",
    "وحدة",
    "وحدات",
    "غرفة",
    "غرف",
    "شقة",
    "فيلا",
)


DESCRIPTIVE_PROJECT_QUESTION_TERMS = (
    "amenity",
    "amenities",
    "facility",
    "facilities",
    "clubhouse",
    "club house",
    "delivery",
    "handover",
    "maintenance",
    "reservation",
    "developer",
    "مرافق",
    "خدمات",
    "نادي",
    "استلام",
    "تسليم",
    "صيانة",
    "حجز",
    "المطور",
)


def is_project_inventory_question(query: str) -> bool:
    normalized = normalize_text(query)
    if any(normalize_text(term) in normalized for term in STRONG_INVENTORY_QUESTION_TERMS):
        return True
    if any(normalize_text(term) in normalized for term in DESCRIPTIVE_PROJECT_QUESTION_TERMS):
        return False
    return any(term in normalized for term in ("available", "availability", "متاح", "متاحة"))


def project_inventory_matches(
    query: str,
    project: Project,
    properties: Iterable[Property],
) -> list[Property]:
    """Return exact, available project units using structured inventory only."""
    project_units = [
        item
        for item in available_properties(properties)
        if item.project_id == project.project_id
    ]
    requirements = heuristic_extract(query, [project.location])
    return [item for item in project_units if strict_match(item, requirements)]


def answer_project_inventory_question(
    query: str,
    project: Project,
    properties: Iterable[Property],
    *,
    arabic: bool = False,
) -> tuple[str, list[Property]]:
    matches = project_inventory_matches(query, project, properties)
    if not matches:
        if arabic:
            return (
                f"مفيش وحدات متاحة مطابقة للطلب ده في {project.project_name} "
                "ضمن المخزون الحالي.",
                [],
            )
        return (
            f"No available units matching that request are listed for {project.project_name} "
            "in the current inventory.",
            [],
        )
    preview = "; ".join(
        (
            f"{item.property_id} — {item.title}، {item.bedrooms} غرف، {format_egp_ar(item.price)}"
            if arabic
            else f"{item.property_id} — {item.title}, {item.bedrooms} bedrooms, {format_egp(item.price)}"
        )
        for item in matches[:3]
    )
    if arabic:
        unit_word = "وحدة متاحة" if len(matches) == 1 else "وحدات متاحة"
        return (
            f"لقيت {len(matches)} {unit_word} في مخزون {project.project_name}: {preview}.",
            matches,
        )
    return (
        f"I found {len(matches)} available {'unit' if len(matches) == 1 else 'units'} in the "
        f"structured inventory for {project.project_name}: {preview}.",
        matches,
    )
