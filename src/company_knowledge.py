from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Mapping

from src.config import ROOT_DIR
from src.utils import normalize_text


DEFAULT_COMPANY_KNOWLEDGE_PATH = ROOT_DIR / "data" / "company-knowledge.json"


@dataclass(frozen=True)
class CompanyKnowledge:
    demo_data: bool
    company: Mapping[str, str]
    policies: Mapping[str, Mapping[str, str]]


@lru_cache(maxsize=4)
def load_company_knowledge(
    path: Path = DEFAULT_COMPANY_KNOWLEDGE_PATH,
) -> CompanyKnowledge:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return CompanyKnowledge(
        demo_data=bool(payload.get("demo_data", True)),
        company=dict(payload.get("company", {})),
        policies={
            str(key): dict(value)
            for key, value in dict(payload.get("policies", {})).items()
        },
    )


def _normalized(value: str) -> str:
    return normalize_text(value).replace("\u0654", "").replace("\u0655", "")


COMPANY_TOPIC_TERMS = {
    "hours": (
        "working hours",
        "opening hours",
        "when are you open",
        "are you open",
        "open on friday",
        "office hours",
        "مواعيد العمل",
        "مواعيدكم",
        "بتفتحوا امتى",
        "شغالين امتى",
        "شغالين من كام",
        "الجمعة شغالين",
    ),
    "office": (
        "your office",
        "office location",
        "where are you located",
        "your location",
        "عنوان المكتب",
        "مكان المكتب",
        "مكتبكم فين",
        "عنوانكم",
        "مقر الشركة",
        "الشركة مقرها",
        "مكان الشركة",
        "عنوان الشركة",
        "فين المكتب",
        "المكتب فين",
        "فين الشركة",
        "الشركة فين",
    ),
    "contact": (
        "contact you",
        "contact details",
        "contact nova",
        "how can i contact",
        "phone number",
        "whatsapp",
        "email",
        "اتواصل",
        "رقمكم",
        "رقم التليفون",
        "واتساب",
        "الواتساب",
        "البريد",
        "الايميل",
    ),
    "company": (
        "who are you",
        "about nova",
        "what is nova",
        "مين nova",
        "عن nova",
    ),
}


POLICY_TOPIC_TERMS = {
    "cancellation": (
        "cancel",
        "cancellation",
        "refund",
        "الغاء",
        "إلغاء",
        "الغي",
        "ألغي",
        "العربون بيرجع",
        "استرداد",
    ),
    "required_documents": (
        "documents",
        "paperwork",
        "national id",
        "passport",
        "مستندات",
        "اوراق",
        "أوراق",
        "بطاقة",
        "جواز سفر",
    ),
    "reservation": (
        "reservation policy",
        "reserve a unit",
        "book a unit",
        "حجز الوحدة",
        "سياسة الحجز",
        "احجز ازاي",
        "العربون",
    ),
    "pricing": (
        "pricing policy",
        "price policy",
        "discount policy",
        "سياسة الاسعار",
        "سياسة الأسعار",
        "سياسة الخصم",
        "الاسعار ثابته",
        "الأسعار ثابتة",
        "prices fixed",
    ),
    "payment_plans": (
        "do you have installment plans",
        "payment plan policy",
        "payment plans",
        "installment plans",
        "offer installments",
        "installments",
        "عندكم تقسيط",
        "انظمة السداد",
        "أنظمة السداد",
        "نظام السداد",
        "نظام الدفع",
        "طرق الدفع",
        "نظام التقسيط",
        "التقسيط",
    ),
    "viewings": (
        "viewing appointment",
        "book a viewing",
        "property viewing",
        "موعد معاينة",
        "حجز معاينة",
    ),
    "availability": (
        "availability policy",
        "is availability guaranteed",
        "سياسة التوافر",
        "التوافر مضمون",
    ),
    "disclaimer": (
        "information disclaimer",
        "is this information final",
        "المعلومات نهائية",
        "اخلاء المسؤولية",
        "إخلاء المسؤولية",
    ),
}


def company_topic(query: str) -> str | None:
    normalized = _normalized(query)
    has_hours = any(
        _normalized(term) in normalized for term in COMPANY_TOPIC_TERMS["hours"]
    )
    has_office = any(
        _normalized(term) in normalized for term in COMPANY_TOPIC_TERMS["office"]
    )
    if has_hours and has_office:
        return "office_hours"
    for topic, terms in COMPANY_TOPIC_TERMS.items():
        if any(_normalized(term) in normalized for term in terms):
            return topic
    return None


def policy_topic(query: str) -> str | None:
    normalized = _normalized(query)
    for topic, terms in POLICY_TOPIC_TERMS.items():
        if any(_normalized(term) in normalized for term in terms):
            return topic
    return None


def answer_company_topic(
    topic: str,
    knowledge: CompanyKnowledge,
    *,
    arabic: bool,
) -> str:
    company = knowledge.company
    office_ar = company.get("office_location_ar") or company.get("office_location", "")
    working_days_ar = company.get("working_days_ar") or company.get("working_days", "")
    working_hours_ar = company.get("working_hours_ar") or company.get("working_hours", "")
    friday_hours_ar = company.get("friday_hours_ar") or company.get("friday_hours", "")
    if topic == "office_hours":
        if arabic:
            return (
                f"مقر NOVA RESIDENCES في {office_ar}. "
                f"مواعيد العمل {working_days_ar}، "
                f"من {working_hours_ar}، والجمعة {friday_hours_ar}."
            )
        return (
            f"The NOVA RESIDENCES office is at {company['office_location']}. "
            f"Working hours are {company['working_days']}, {company['working_hours']}; "
            f"Friday is {company['friday_hours'].lower()}."
        )
    if topic == "hours":
        if arabic:
            return (
                f"مواعيد العمل {working_days_ar}، "
                f"من {working_hours_ar}، والجمعة {friday_hours_ar}."
            )
        return (
            f"NOVA RESIDENCES is open {company['working_days']}, "
            f"{company['working_hours']}. Friday: {company['friday_hours']}."
        )
    if topic == "office":
        return (
            f"مقر NOVA RESIDENCES في {office_ar}."
            if arabic
            else f"The NOVA RESIDENCES office is at {company['office_location']}."
        )
    if topic == "contact":
        if arabic:
            return (
                f"تقدر تتواصل مع NOVA على {company['phone']}، أو واتساب "
                f"{company['whatsapp']}، أو البريد الإلكتروني {company['email']}."
            )
        return (
            f"Contact NOVA by phone at {company['phone']}, WhatsApp at "
            f"{company['whatsapp']}, or email at {company['email']}."
        )
    return (
        f"NOVA RESIDENCES شركة متخصصة في المبيعات والاستشارات العقارية."
        if arabic
        else f"{company['name']} provides {company['business_type'].lower()}."
    )


def answer_policy_topic(
    topic: str,
    knowledge: CompanyKnowledge,
    *,
    arabic: bool,
) -> str:
    policy = knowledge.policies.get(topic)
    if not policy:
        return unconfirmed_answer(arabic=arabic)
    return str(policy.get("ar" if arabic else "en") or unconfirmed_answer(arabic=arabic))


def unconfirmed_answer(*, arabic: bool) -> str:
    if arabic:
        return (
            "المعلومة دي مش متوفرة عندي بشكل مؤكد حاليًا، "
            "ويقدر مستشار مبيعات من NOVA يأكدها لك."
        )
    return (
        "I don't have confirmed information for that yet. "
        "A NOVA sales advisor can confirm it for you."
    )
