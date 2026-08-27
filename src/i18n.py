"""Small Arabic-first customer copy layer for the AqarFlow MVP."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.models import Property


AR_EG: dict[str, str] = {
    "nav.home": "الرئيسية",
    "nav.projects": "المشاريع",
    "nav.properties": "الوحدات",
    "nav.saved": "المحفوظات",
    "nav.contact": "تواصل معانا",
    "nav.label": "التنقل الرئيسي",
    "hero.eyebrow": "بحث عقاري أسهل وأوضح",
    "hero.title": "<span class=\"hero-line hero-line-primary\">قولنا بتدور على إيه..</span><span class=\"hero-line hero-line-accent\">وإحنا نرشحلك الأنسب</span>",
    "hero.body": "قولنا ميزانيتك واحتياجاتك، وهنرشحلك أقرب الوحدات المتاحة لطلبك.",
    "hero.search_label": "بتدور على إيه؟",
    "hero.search_placeholder": "مثلاً: عايز شقة 3 غرف في حدود 3.5 مليون، مقدم 500 ألف وقسط حوالي 25 ألف...",
    "hero.search_cta": "اعرض أنسب الوحدات",
    "hero.quick": "جرّب بحث سريع",
    "hero.priority_title": "اختيارات مترتبة حسب أولوياتك",
    "hero.priority_body": "وحدات متاحة فعلاً، تفاصيل سداد واضحة، وترشيحات أقل لكن أنسب.",
    "hero.demo": "المعروض حالياً بيانات تجريبية خيالية لتقييم المنتج، ومش إعلانات عقارية حقيقية.",
    "quick.under_3m": "شقة أقل من 3 مليون",
    "quick.under_3m_prompt": "عايز شقة أقل من 3 مليون جنيه",
    "quick.three_bedrooms": "3 غرف",
    "quick.three_bedrooms_prompt": "عايز شقة 3 غرف نوم",
    "quick.ready": "جاهزة للاستلام",
    "quick.ready_prompt": "عايز شقة جاهزة للاستلام",
    "quick.low_deposit": "أقل مقدم",
    "quick.low_deposit_prompt": "اعرضلي الشقق بأقل مقدم ممكن",
    "quick.clear": "مسح الاختيارات",
    "quick.selected": "محدد",
    "search.empty": "قولنا شوية تفاصيل عن الوحدة اللي بتدور عليها.",
    "search.finding": "بندورلك على أنسب الوحدات المتاحة...",
    "search.updating": "بنحدّث الترشيحات حسب طلبك...",
    "search.closest_consultant": "لقينالك أقرب اختيارات متاحة، ووضحنا أي نقطة مختلفة عن طلبك.",
    "search.exact_consultant": "لقينالك أنسب الوحدات المتاحة حسب طلبك.",
    "search.refined_consultant": "حدّثنا الترشيحات حسب المعلومة الجديدة: {value}.",
    "search.selected_eyebrow": "اختيارات مناسبة ليك",
    "search.strongest": "أنسب الترشيحات ليك",
    "search.updated": "الترشيحات بعد تحديث {value}",
    "search.relaxed": "ملقيناش وحدة مطابقة لكل طلباتك بالظبط، فضمّنا أقرب اختيارات متاحة. أي اختلاف عن طلبك موضح على كارت الوحدة.",
    "search.none": "ملقيناش وحدة مناسبة في المعروض الحالي. تقدر تبعت طلبك وفريق المبيعات يساعدك بأقرب اختيار.",
    "search.summary_empty": "بنعرض أقرب الوحدات المتاحة",
    "featured.eyebrow": "المعروض حالياً",
    "featured.title": "وحدات مميزة",
    "featured.subtitle": "نظرة سريعة على وحدات متاحة",
    "featured.view_all": "عرض كل الوحدات",
    "properties.eyebrow": "تصفح المعروض",
    "properties.title": "كل الوحدات",
    "properties.count": "{count} وحدة متاحة",
    "properties.empty": "مفيش وحدات متاحة للعرض حاليًا.",
    "properties.load_more": "عرض وحدات أكتر",
    "followup.intro": "معلومة واحدة هتخلّي الترشيحات أدق:",
    "followup.update": "تحديث الترشيحات",
    "followup.caption": "ممكن كمان ترد على السؤال من خانة المحادثة تحت.",
    "followup.chat_placeholder": "ضيف أي تفضيل تاني علشان نحدّث الترشيحات...",
    "card.featured": "مميزة",
    "card.available": "متاحة",
    "card.match": "تطابق {score}%",
    "card.closest": "أقرب اختيار: {details}",
    "card.bedrooms": "{count} غرف",
    "card.bathrooms": "{count} حمام",
    "card.down_payment": "المقدم",
    "card.installment": "القسط",
    "card.view_details": "عرض التفاصيل",
    "card.compare": "قارن",
    "card.added": "تمت الإضافة",
    "card.interest": "مهتم بالوحدة",
    "card.save": "حفظ",
    "card.saved": "محفوظة",
    "card.remove_saved": "إزالة من المحفوظات",
    "card.save_help": "احفظ الوحدة علشان ترجع لها بعدين",
    "card.remove_help": "شيل الوحدة من المحفوظات",
    "card.compare_limit": "تقدر تقارن بين 3 وحدات بحد أقصى.",
    "details.kicker": "تفاصيل الوحدة",
    "details.close": "إغلاق",
    "details.delivery": "الاستلام",
    "details.finishing": "التشطيب",
    "details.availability": "الحالة",
    "details.payment_plan": "نظام السداد",
    "details.price": "سعر الوحدة",
    "details.remaining": "المبلغ المتبقي",
    "details.official_installment": "القسط المعلن",
    "details.duration": "مدة التقسيط",
    "details.why": "ليه الوحدة دي مناسبة ليك؟",
    "details.amenities": "الخدمات",
    "details.add_compare": "إضافة للمقارنة",
    "details.current_available": "متاحة ضمن الوحدات الحالية",
    "projects.eyebrow": "استكشف المشروعات",
    "projects.title": "المشاريع",
    "projects.subtitle": "كل التفاصيل مبنية على بيانات المشروعات المتاحة",
    "projects.view": "عرض المشروع",
    "projects.assistant": "مساعد المشروع",
    "projects.ask_title": "اسأل عن المشروع",
    "projects.question": "سؤالك عن المشروع",
    "projects.placeholder": "اسأل عن الخدمات، الاستلام، أنظمة الحجز، أو الوحدات المتاحة...",
    "projects.ask": "اسأل عن المشروع",
    "projects.empty_question": "اكتب سؤالك عن المشروع الأول.",
    "projects.matches": "وحدات مناسبة لسؤالك عن المشروع",
    "projects.details": "تفاصيل المشروع",
    "projects.all": "كل المشاريع",
    "projects.about": "عن المشروع",
    "projects.amenities": "الخدمات",
    "projects.info": "معلومات المشروع",
    "projects.developer": "المطور العقاري",
    "projects.location": "الموقع",
    "projects.delivery": "الاستلام",
    "projects.reservation": "نظام الحجز",
    "projects.maintenance": "الصيانة",
    "projects.inventory": "المعروض الحالي",
    "projects.available_units": "الوحدات المتاحة",
    "projects.available_only": "الوحدات المسجلة كمتاحة فقط",
    "projects.no_units": "مفيش وحدات متاحة حالياً في المشروع ده.",
    "saved.eyebrow": "اختياراتك",
    "saved.title": "الوحدات المحفوظة",
    "saved.subtitle": "أحدث تفاصيل الوحدات اللي حفظتها على المتصفح ده",
    "saved.empty": "لسه ما حفظتش أي وحدات. استخدم زر الحفظ على أي وحدة علشان تضيفها هنا.",
    "saved.caption": "الأسعار وأنظمة السداد وحالة الوحدة معروضة من أحدث بيانات حالية. الوحدات المحجوزة أو المباعة بتفضل ظاهرة بحالتها الصحيحة.",
    "saved.preparing": "بنجهز ملف الوحدات المحفوظة...",
    "saved.export": "تحميل الوحدات المحفوظة PDF",
    "compare.title": "مقارنة الوحدات",
    "compare.caption": "مقارنة مباشرة باستخدام بيانات الوحدات الحالية فقط.",
    "compare.add_more": "ضيف وحدة تانية للمقارنة. تقدر تقارن بين 3 وحدات بحد أقصى.",
    "compare.feature": "المواصفة",
    "compare.price": "السعر",
    "compare.area": "المساحة",
    "compare.bedrooms": "غرف النوم",
    "compare.bathrooms": "الحمامات",
    "compare.down_payment": "المقدم",
    "compare.installment": "القسط الشهري",
    "compare.duration": "مدة التقسيط",
    "compare.delivery": "الاستلام",
    "compare.finishing": "التشطيب",
    "compare.location": "الموقع",
    "compare.match": "نسبة التطابق",
    "compare.remove": "إزالة {title} من المقارنة",
    "compare.need_two": "اختار وحدة تانية علشان تشوف مقارنة واضحة.",
    "lead.title": "تواصل مع فريق المبيعات",
    "lead.item_caption": "طلبك هيشمل {title} · {price}",
    "lead.generic_caption": "سيب بياناتك وفريق المبيعات هيساعدك بأفضل اختيار متاح.",
    "lead.name": "الاسم",
    "lead.name_placeholder": "اكتب اسمك بالكامل",
    "lead.phone": "رقم الموبايل",
    "lead.contact_time": "الوقت المناسب للتواصل (اختياري)",
    "lead.morning": "الصبح (9 ص - 12 م)",
    "lead.afternoon": "بعد الظهر (12 م - 5 م)",
    "lead.evening": "بالليل (5 م - 9 م)",
    "lead.consent": "موافق إن فريق المبيعات يتواصل معايا بخصوص الطلب ده.",
    "lead.submit": "إرسال الطلب",
    "lead.consent_warning": "أكد موافقتك إن فريق المبيعات يتواصل معاك.",
    "lead.name_required": "اكتب اسمك علشان نقدر نسجل الطلب.",
    "lead.phone_invalid": "اكتب رقم موبايل صحيح علشان نقدر نتواصل معاك.",
    "lead.success": "تم إرسال طلبك لفريق المبيعات، وهنتواصل معاك قريب.",
    "lead.saved_email_failed": "تم تسجيل بياناتك بنجاح، لكن تعذر إرسال إشعار البريد لفريق المبيعات حاليًا.",
    "lead.saved_email_not_configured": "تم تسجيل بياناتك بنجاح. إشعار البريد لفريق المبيعات غير مفعّل حاليًا.",
    "lead.selected": "الوحدة اللي اخترتها:",
    "lead.failed": "مقدرناش نبعت طلبك دلوقتي. جرّب تاني بعد شوية.",
    "footer.contact": "تواصل معانا",
    "footer.phone": "الموبايل",
    "footer.location": "الموقع",
    "footer.email": "البريد الإلكتروني",
    "footer.disclaimer": "تفاصيل الوحدات والأسعار خاضعة للتوافر وللعقد الرسمي مع الشركة.",
    "inventory.failed": "حصلت مشكلة مؤقتة في تحميل الوحدات. جرّب تاني بعد شوية.",
    "inventory.contact": "تقدر كمان تتواصل مع {company} على {phone} أو {email}.",
    "error.ai_unavailable": "المساعد مش متاح دلوقتي. جرّب تاني بعد شوية.",
    "error.ai_timeout": "المساعد أخد وقت أطول من المتوقع. جرّب تاني بعد شوية.",
    "error.ai_config": "المساعد العقاري مش متاح دلوقتي. تقدر تكمّل تصفح الوحدات أو تتواصل معانا.",
}


STATUS_AR = {
    "available": "متاحة",
    "reserved": "محجوزة",
    "sold": "مباعة",
}

PROPERTY_TYPE_AR = {
    "apartment": "شقة",
    "studio": "استوديو",
    "villa": "فيلا",
    "townhouse": "تاون هاوس",
    "town house": "تاون هاوس",
    "duplex": "دوبلكس",
    "chalet": "شاليه",
    "penthouse": "بنتهاوس",
    "shop": "محل",
    "retail": "محل تجاري",
    "commercial retail": "محل تجاري",
    "office": "مكتب إداري",
    "administrative": "مكتب إداري",
    "administrative office": "مكتب إداري",
    "clinic": "عيادة",
    "commercial": "وحدة تجارية",
}

FINISHING_AR = {
    "fully finished": "تشطيب كامل",
    "semi-finished": "نصف تشطيب",
    "semi finished": "نصف تشطيب",
    "core & shell": "بدون تشطيب",
    "core and shell": "بدون تشطيب",
}

FREQUENCY_AR = {
    "monthly": "شهري",
    "quarterly": "ربع سنوي",
    "semi annual": "نصف سنوي",
    "semi-annual": "نصف سنوي",
    "annual": "سنوي",
}

MATCH_LABEL_AR = {
    "Best Match": "أنسب اختيار",
    "Best Value": "أفضل قيمة مقابل السعر",
    "Alternative Option": "اختيار بديل",
}

PROJECT_TEXT_AR = {
    "A fictional low-density residential community with landscaped courtyards and contemporary family homes.": "مجتمع سكني خيالي منخفض الكثافة، فيه ساحات خضراء ووحدات عائلية بتصميمات عصرية.",
    "A fictional coastal-inspired community combining year-round residences with relaxed outdoor spaces near New Damietta.": "مجتمع خيالي بطابع ساحلي قريب من دمياط الجديدة، بيجمع بين السكن طوال السنة والمساحات المفتوحة الهادية.",
    "A fictional west-Cairo neighborhood of apartments and townhouses designed around shaded gardens and walkable amenities.": "مجتمع خيالي في غرب القاهرة يضم شقق وتاون هاوس حوالين حدائق مظللة وخدمات قريبة للمشي.",
    "Phased delivery from Q4 2028.": "الاستلام على مراحل بداية من الربع الرابع 2028.",
    "Selected units are ready; remaining phases deliver through Q3 2027.": "وحدات مختارة جاهزة للاستلام، وباقي المراحل لحد الربع الثالث 2027.",
    "Apartment buildings deliver from Q2 2027; townhouses from Q2 2028.": "استلام عمارات الشقق بداية من الربع الثاني 2027، والتاون هاوس من الربع الثاني 2028.",
    "Estimated maintenance deposit is 8% and is subject to the official contract.": "وديعة الصيانة التقديرية 8% وتخضع للعقد الرسمي.",
    "Estimated maintenance deposit is 7%, subject to unit contract.": "وديعة الصيانة التقديرية 7% وتخضع لعقد الوحدة.",
    "Estimated maintenance deposit is 8.5%, subject to final contract.": "وديعة الصيانة التقديرية 8.5% وتخضع للعقد النهائي.",
    "Reservation starts from 50,000 EGP and is refundable for 7 days, subject to the official reservation form.": "جدية الحجز تبدأ من 50,000 جنيه، وقابلة للاسترداد خلال 7 أيام حسب استمارة الحجز الرسمية.",
    "Reservation starts from 40,000 EGP and is subject to availability and company approval.": "جدية الحجز تبدأ من 40,000 جنيه، حسب التوافر وموافقة الشركة.",
    "Reservation starts from 75,000 EGP. Allocation is confirmed only after signed documents and payment.": "جدية الحجز تبدأ من 75,000 جنيه، وتأكيد التخصيص بيتم بعد توقيع المستندات والسداد.",
    "Clubhouse": "كلوب هاوس",
    "Community clubhouse": "كلوب هاوس للمشروع",
    "Swimming pools": "حمامات سباحة",
    "Jogging track": "مسار للجري",
    "Children's play areas": "مناطق ألعاب للأطفال",
    "24/7 security": "أمن على مدار الساعة",
    "Underground parking": "جراجات تحت الأرض",
    "Lagoon pool": "حمام سباحة لاجون",
    "Landscaped promenade": "ممشى وسط مساحات خضراء",
    "Padel court": "ملعب بادل",
    "Retail strip": "منطقة تجارية",
    "Residents' lounge": "لاونج للسكان",
    "Fitness studio": "استوديو لياقة بدنية",
    "Central park": "حديقة مركزية",
    "Cycling paths": "مسارات للدراجات",
    "Nursery": "حضانة",
    "Gated security": "أمن وبوابات دخول",
}


def t(key: str, **values: Any) -> str:
    text = AR_EG[key]
    return text.format(**values) if values else text


def has_arabic(value: str) -> bool:
    return bool(re.search(r"[\u0600-\u06ff]", value or ""))


def use_arabic_response(value: str) -> bool:
    """Arabic and mixed messages get Arabic; clearly English-only messages get English."""

    text = value or ""
    return has_arabic(text) or not bool(re.search(r"[A-Za-z]", text))


def format_egp_ar(value: float | int | None) -> str:
    return "—" if value is None else f"{value:,.0f} جنيه"


def format_area_ar(value: float | int | None) -> str:
    return "—" if value is None else f"{value:,.0f} م²"


def format_years_ar(value: float | int | None) -> str:
    if value in (None, 0):
        return "—"
    return f"{float(value):g} سنين"


def status_ar(value: str) -> str:
    return STATUS_AR.get((value or "").strip().lower(), value)


def property_type_ar(value: str) -> str:
    return PROPERTY_TYPE_AR.get((value or "").strip().lower(), value)


def finishing_ar(value: str) -> str:
    return FINISHING_AR.get((value or "").strip().lower(), value)


def frequency_ar(value: str) -> str:
    return FREQUENCY_AR.get((value or "").strip().lower(), value)


def delivery_ar(value: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized in {"ready to move", "ready now", "immediate delivery"}:
        return "جاهزة للاستلام"
    return value


def match_label_ar(value: str) -> str:
    return MATCH_LABEL_AR.get(value, value)


def project_text_ar(value: str) -> str:
    """Translate known demo project copy at presentation time without mutating source data."""

    return PROJECT_TEXT_AR.get(value, value)


def project_list_ar(values: list[str] | tuple[str, ...]) -> str:
    return " · ".join(project_text_ar(value) for value in values)


def translate_reason(reason: str) -> str:
    exact = {
        "Within your stated budget": "السعر جوه حدود ميزانيتك",
        "Down payment is within your limit": "المقدم جوه الحد المناسب ليك",
        "Installment fits your monthly limit": "القسط مناسب لحدك الشهري",
        "Among the lowest listed down payments": "من أقل المقدمات المسجلة بين الاختيارات المناسبة",
        "Available in the current collection": "متاحة ضمن الوحدات الحالية",
        "Closest available option": "أقرب اختيار متاح لطلبك",
    }
    if reason in exact:
        return exact[reason]
    patterns = (
        (r"^In (.+), as requested$", lambda m: f"في {m.group(1)} زي ما طلبت"),
        (r"^(.+) matches your preferred type$", lambda _m: "نوع الوحدة مطابق لطلبك"),
        (r"^(\d+) bedrooms as requested$", lambda m: f"{m.group(1)} غرف نوم زي ما طلبت"),
        (r"^Meets your (.+) m² minimum$", lambda m: f"المساحة بتلبي الحد الأدنى المطلوب: {m.group(1)} م²"),
        (r"^(.+) finishing as preferred$", lambda m: f"التشطيب مطابق لطلبك: {finishing_ar(m.group(1))}"),
        (r"^Delivery preference met: (.+)$", lambda m: f"موعد الاستلام مناسب ليك: {delivery_ar(m.group(1))}"),
    )
    for pattern, renderer in patterns:
        match = re.match(pattern, reason)
        if match:
            return renderer(match)
    return reason


def translate_relaxation(detail: str) -> str:
    exact = {
        "Above your stated budget": "السعر أعلى من الميزانية اللي حددتها",
        "Closest available alternative": "أقرب اختيار بديل متاح",
    }
    if detail in exact:
        return exact[detail]
    patterns = (
        (r"^Price is (.+) above your budget$", lambda m: f"السعر أعلى من ميزانيتك بنسبة {m.group(1)}"),
        (r"^Down payment is (.+) above your limit$", lambda m: f"المقدم أعلى من الحد اللي حددته بنسبة {m.group(1)}"),
        (r"^Installment is (.+) above your limit$", lambda m: f"القسط أعلى من الحد اللي حددته بنسبة {m.group(1)}"),
        (r"^Offers (\d+) bedrooms instead of (\d+)$", lambda m: f"فيها {m.group(1)} غرف بدل {m.group(2)}"),
        (r"^Area is (.+) below your preference$", lambda m: f"المساحة أقل من طلبك بنسبة {m.group(1)}"),
        (r"^Located nearby in (.+)$", lambda m: f"في منطقة قريبة: {m.group(1)}"),
        (r"^Finishing is (.+)$", lambda m: f"التشطيب: {finishing_ar(m.group(1))}"),
        (r"^Delivery is (.+)$", lambda m: f"الاستلام: {delivery_ar(m.group(1))}"),
        (r"^Property type is (.+)$", lambda m: f"نوع الوحدة: {property_type_ar(m.group(1))}"),
        (r"^Located in (.+)$", lambda m: f"الموقع: {m.group(1)}"),
        (r"^Offers (\d+) bedrooms$", lambda m: f"الوحدة فيها {m.group(1)} غرف نوم"),
    )
    for pattern, renderer in patterns:
        match = re.match(pattern, detail)
        if match:
            return renderer(match)
    return detail


def comparison_summary_ar(items: list[Property]) -> str:
    if len(items) < 2:
        return t("compare.need_two")
    least_expensive = min(items, key=lambda item: item.price)
    largest = max(items, key=lambda item: item.area_m2)
    lowest_installment = min(items, key=lambda item: item.installment_amount)
    statements = [
        f"{least_expensive.title} أقل سعر إجمالي: {format_egp_ar(least_expensive.price)}"
    ]
    if largest.property_id != least_expensive.property_id:
        statements.append(
            f"{largest.title} أكبر مساحة: {format_area_ar(largest.area_m2)}"
        )
    if lowest_installment.property_id not in {
        least_expensive.property_id,
        largest.property_id,
    }:
        statements.append(
            f"{lowest_installment.title} أقل قسط معلن: "
            f"{format_egp_ar(lowest_installment.installment_amount)} / "
            f"{frequency_ar(lowest_installment.installment_frequency)}"
        )
    return "، و".join(statements) + "."
