from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from src.llm import heuristic_extract, next_follow_up, parse_amount
from src.models import Requirements
from src.utils import normalize_text


@dataclass(frozen=True)
class PendingFollowUp:
    field: str
    question: str
    placeholder: str
    question_ar: str
    placeholder_ar: str

    def localized_question(self, *, arabic: bool) -> str:
        return self.question_ar if arabic else self.question

    def localized_placeholder(self, *, arabic: bool) -> str:
        return self.placeholder_ar if arabic else self.placeholder


FOLLOW_UP_PROMPTS = {
    "property_type": PendingFollowUp(
        field="property_type",
        question="What type of property would you prefer—an apartment, villa, townhouse, or chalet?",
        placeholder="Enter your preferred property type...",
        question_ar="تحب الوحدة تكون شقة ولا فيلا ولا تاون هاوس ولا شاليه؟",
        placeholder_ar="اكتب نوع الوحدة اللي بتدور عليها...",
    ),
    "budget_max": PendingFollowUp(
        field="budget_max",
        question="What is the highest total price you would be comfortable with?",
        placeholder="Enter your maximum budget, for example 3.5M...",
        question_ar="أقصى ميزانية مناسبة ليك كام؟",
        placeholder_ar="مثلاً 3.5 مليون جنيه...",
    ),
    "location": PendingFollowUp(
        field="location",
        question="Which area or city would you prefer?",
        placeholder="Enter your preferred area or city...",
        question_ar="تحب تكون الوحدة في أنهي منطقة أو مدينة؟",
        placeholder_ar="مثلاً دمياط الجديدة أو القاهرة الجديدة...",
    ),
    "down_payment_max": PendingFollowUp(
        field="down_payment_max",
        question="What is the highest down payment you would prefer?",
        placeholder="Enter your maximum down payment...",
        question_ar="أقصى مقدم مناسب ليك كام؟",
        placeholder_ar="مثلاً 500 ألف جنيه...",
    ),
    "installment_max": PendingFollowUp(
        field="installment_max",
        question="What is the highest installment amount you would prefer?",
        placeholder="Enter your maximum installment...",
        question_ar="أقصى قسط مناسب ليك كام؟",
        placeholder_ar="مثلاً 25 ألف جنيه...",
    ),
    "bedrooms": PendingFollowUp(
        field="bedrooms",
        question="How many bedrooms would you prefer?",
        placeholder="Enter the number of bedrooms...",
        question_ar="محتاج كام غرفة نوم؟",
        placeholder_ar="مثلاً 3 غرف...",
    ),
    "delivery_preference": PendingFollowUp(
        field="delivery_preference",
        question="When would you prefer the property to be delivered?",
        placeholder="For example, ready to move or 2028...",
        question_ar="تفضل الوحدة تكون جاهزة للاستلام ولا استلامها بعد فترة؟",
        placeholder_ar="مثلاً جاهزة للاستلام أو استلام 2028...",
    ),
    "finishing": PendingFollowUp(
        field="finishing",
        question="What finishing level would you prefer?",
        placeholder="For example, fully finished...",
        question_ar="تفضل مستوى التشطيب يكون إيه؟",
        placeholder_ar="مثلاً تشطيب كامل أو نصف تشطيب...",
    ),
}


LOCATION_ALIASES = {
    "دمياط الجديدة": "New Damietta",
    "نيو دمياط": "New Damietta",
    "القاهرة الجديدة": "New Cairo",
    "التجمع الخامس": "New Cairo",
    "الشيخ زايد": "Sheikh Zayed",
    "مدينة الشيخ زايد": "Sheikh Zayed",
    "مدينة المستقبل": "Mostakbal City",
    "مدينتي": "Madinaty",
    "السادس من اكتوبر": "6th of October",
    "6 اكتوبر": "6th of October",
}


def contains_arabic(value: str) -> bool:
    return bool(re.search(r"[\u0600-\u06ff]", value))


def build_pending_follow_up(requirements: Requirements) -> PendingFollowUp | None:
    """Represent the existing follow-up policy as structured session state."""
    question = next_follow_up(requirements)
    if question is None:
        return None
    for field in ("property_type", "budget_max", "location"):
        if getattr(requirements, field) in (None, ""):
            prompt = FOLLOW_UP_PROMPTS[field]
            return PendingFollowUp(
                field=prompt.field,
                question=question,
                placeholder=prompt.placeholder,
                question_ar=prompt.question_ar,
                placeholder_ar=prompt.placeholder_ar,
            )
    return None


def _canonical_location(answer: str, known_locations: Iterable[str]) -> str:
    cleaned = answer.strip().strip(".,،")
    normalized = normalize_text(cleaned)
    locations = tuple(known_locations)
    for candidate in sorted(locations, key=len, reverse=True):
        candidate_normalized = normalize_text(candidate)
        if candidate_normalized in normalized or normalized in candidate_normalized:
            return candidate
    aliased = next(
        (
            canonical
            for alias, canonical in LOCATION_ALIASES.items()
            if normalize_text(alias) == normalized
        ),
        None,
    )
    if aliased:
        for candidate in locations:
            if normalize_text(candidate) == normalize_text(aliased):
                return candidate
        return aliased
    return cleaned


def _standalone_amount(answer: str) -> float | None:
    translated = answer.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(m|mn|million|millions|مليون|ملايين|k|thousand|thousands|الف|ألف)?",
        translated,
        flags=re.IGNORECASE,
    )
    return parse_amount(match.group(1), match.group(2)) if match else None


def parse_follow_up_value(
    field: str,
    answer: str,
    *,
    known_locations: Iterable[str] = (),
):
    """Parse a short answer in the context of the field the assistant requested."""
    if field not in FOLLOW_UP_PROMPTS:
        raise ValueError(f"Unsupported follow-up field: {field}")
    cleaned = answer.strip()
    if not cleaned:
        raise ValueError("اكتب تفضيلك الأول علشان نحدّث الترشيحات.")

    extracted = heuristic_extract(cleaned, known_locations)
    extracted_value = getattr(extracted, field)
    if extracted_value not in (None, ""):
        return extracted_value

    if field == "location":
        return _canonical_location(cleaned, known_locations)
    if field in {"budget_max", "down_payment_max", "installment_max"}:
        value = _standalone_amount(cleaned)
        if value is None or value <= 0:
            raise ValueError("اكتب مبلغ صحيح، مثلاً 3.5 مليون أو 500 ألف.")
        return value
    if field == "bedrooms":
        match = re.search(r"\d+", cleaned.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
        if not match or int(match.group()) <= 0:
            raise ValueError("اكتب عدد غرف نوم صحيح.")
        return int(match.group())
    if field == "property_type":
        return cleaned.title()
    if field in {"finishing", "delivery_preference"}:
        return cleaned
    raise ValueError(f"Unsupported follow-up field: {field}")


def apply_follow_up_answer(
    requirements: Requirements,
    pending: PendingFollowUp,
    answer: str,
    *,
    known_locations: Iterable[str] = (),
) -> Requirements:
    value = parse_follow_up_value(pending.field, answer, known_locations=known_locations)
    return requirements.with_value(**{pending.field: value})
