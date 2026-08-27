from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Mapping


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    number = _float(value)
    return int(number) if number is not None else None


def _bool(value: Any) -> bool:
    return _text(value).lower() in {"1", "true", "yes", "y"}


def _urls(value: Any) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(_text(item) for item in value if _text(item))
    return tuple(item.strip() for item in _text(value).split("|") if item.strip())


@dataclass(frozen=True)
class Property:
    property_id: str
    project_id: str
    title: str
    property_type: str
    location: str
    price: float
    area_m2: float
    bedrooms: int
    bathrooms: int
    down_payment: float
    installment_amount: float
    installment_frequency: str
    installment_years: float
    delivery_date: str
    finishing: str
    status: str
    featured: bool = False
    cover_image_url: str = ""
    image_urls: tuple[str, ...] = field(default_factory=tuple)
    floor_plan_url: str = ""
    last_updated: str = ""

    @classmethod
    def from_mapping(cls, row: Mapping[str, Any]) -> "Property":
        return cls(
            property_id=_text(row.get("property_id")),
            project_id=_text(row.get("project_id")),
            title=_text(row.get("title")),
            property_type=_text(row.get("property_type")),
            location=_text(row.get("location")),
            price=_float(row.get("price")) or 0,
            area_m2=_float(row.get("area_m2")) or 0,
            bedrooms=_int(row.get("bedrooms")) or 0,
            bathrooms=_int(row.get("bathrooms")) or 0,
            down_payment=_float(row.get("down_payment")) or 0,
            installment_amount=_float(row.get("installment_amount")) or 0,
            installment_frequency=_text(row.get("installment_frequency")) or "Monthly",
            installment_years=_float(row.get("installment_years")) or 0,
            delivery_date=_text(row.get("delivery_date")),
            finishing=_text(row.get("finishing")),
            status=_text(row.get("status")),
            featured=_bool(row.get("featured")),
            cover_image_url=_text(row.get("cover_image_url")),
            image_urls=_urls(row.get("image_urls")),
            floor_plan_url=_text(row.get("floor_plan_url")),
            last_updated=_text(row.get("last_updated")),
        )


@dataclass(frozen=True)
class Project:
    project_id: str
    project_name: str
    developer: str
    location: str
    description: str
    amenities: tuple[str, ...]
    delivery_information: str
    maintenance_information: str
    reservation_information: str
    project_image_urls: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_mapping(cls, row: Mapping[str, Any]) -> "Project":
        return cls(
            project_id=_text(row.get("project_id")),
            project_name=_text(row.get("project_name")),
            developer=_text(row.get("developer")),
            location=_text(row.get("location")),
            description=_text(row.get("description")),
            amenities=_urls(row.get("amenities")),
            delivery_information=_text(row.get("delivery_information")),
            maintenance_information=_text(row.get("maintenance_information")),
            reservation_information=_text(row.get("reservation_information")),
            project_image_urls=_urls(row.get("project_image_urls")),
        )


@dataclass(frozen=True)
class Requirements:
    property_type: str | None = None
    location: str | None = None
    budget_max: float | None = None
    down_payment_max: float | None = None
    installment_max: float | None = None
    bedrooms: int | None = None
    area_min: float | None = None
    purpose: str | None = None
    finishing: str | None = None
    delivery_preference: str | None = None
    other_preferences: tuple[str, ...] = field(default_factory=tuple)

    def merge(self, newer: "Requirements") -> "Requirements":
        values = asdict(self)
        for key, value in asdict(newer).items():
            if value not in (None, "", (), []):
                values[key] = tuple(value) if key == "other_preferences" else value
        return Requirements(**values)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def with_value(self, **changes: Any) -> "Requirements":
        return replace(self, **changes)


LOWEST_DOWN_PAYMENT_PREFERENCE = "Lowest possible down payment"


@dataclass(frozen=True)
class MatchResult:
    property: Property
    score: int
    reasons: tuple[str, ...]
    relaxed_constraints: tuple[str, ...] = field(default_factory=tuple)
    label: str = "Recommended"


@dataclass(frozen=True)
class Lead:
    lead_id: str
    created_at: str
    name: str
    phone: str
    budget: float | None
    max_down_payment: float | None
    desired_property_type: str
    desired_location: str
    bedrooms: int | None
    purpose: str
    preferred_contact_time: str
    interested_property_id: str
    interested_project_id: str
    match_score: int | None
    lead_status: str
    conversation_summary: str

    @classmethod
    def new(
        cls,
        *,
        lead_id: str,
        name: str,
        phone: str,
        requirements: Requirements,
        property: Property | None,
        match_score: int | None,
        preferred_contact_time: str,
        conversation_summary: str,
    ) -> "Lead":
        return cls(
            lead_id=lead_id,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            name=name.strip(),
            phone=phone.strip(),
            budget=requirements.budget_max,
            max_down_payment=requirements.down_payment_max,
            desired_property_type=requirements.property_type or "",
            desired_location=requirements.location or "",
            bedrooms=requirements.bedrooms,
            purpose=requirements.purpose or "",
            preferred_contact_time=preferred_contact_time.strip(),
            interested_property_id=property.property_id if property else "",
            interested_project_id=property.project_id if property else "",
            match_score=match_score,
            lead_status="New",
            conversation_summary=conversation_summary,
        )

    def as_row(self) -> list[Any]:
        # Google Sheets should receive an empty cell for information the
        # customer did not provide. Passing None leaves representation up to
        # the API/client and makes unknown values less explicit.
        return ["" if value is None else value for value in asdict(self).values()]
