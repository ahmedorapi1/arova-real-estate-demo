from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from src.email_service import EmailDeliveryResult, EmailNotifier
from src.models import (
    LOWEST_DOWN_PAYMENT_PREFERENCE,
    Lead,
    MatchResult,
    Property,
    Requirements,
)
from src.sheets import InventoryRepository
from src.utils import format_egp, get_logger


logger = get_logger(__name__)


class LeadSaveError(RuntimeError):
    pass


@dataclass(frozen=True)
class LeadSubmissionResult:
    lead: Lead
    notification_sent: bool
    notification_status: str


def valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone)
    return 10 <= len(digits) <= 15


def build_conversation_summary(
    requirements: Requirements,
    interested_property: Property | None,
    compared_property_ids: Iterable[str] = (),
    viewed_property_ids: Iterable[str] = (),
    saved_property_ids: Iterable[str] = (),
    selected_project_id: str | None = None,
    conversation_messages: Iterable[str] = (),
) -> str:
    facts: list[str] = []
    if requirements.bedrooms is not None:
        facts.append(f"{requirements.bedrooms}-bedroom")
    if requirements.property_type:
        facts.append(requirements.property_type.lower())
    opening = "Customer is looking for " + ("a " + " ".join(facts) if facts else "a property")
    details: list[str] = []
    if requirements.location:
        details.append(f"in {requirements.location}")
    if requirements.budget_max:
        details.append(f"with a budget up to {format_egp(requirements.budget_max)}")
    if requirements.down_payment_max:
        details.append(f"and a maximum down payment of {format_egp(requirements.down_payment_max)}")
    summary = opening + (" " + " ".join(details) if details else "") + "."
    if requirements.installment_max is not None:
        summary += f" Maximum installment: {format_egp(requirements.installment_max)}."
    if requirements.area_min is not None:
        summary += f" Minimum area: {requirements.area_min:g} m²."
    if requirements.purpose:
        summary += f" Purpose: {requirements.purpose}."
    if requirements.finishing:
        summary += f" Finishing preference: {requirements.finishing}."
    if requirements.delivery_preference:
        summary += f" Delivery preference: {requirements.delivery_preference}."
    if LOWEST_DOWN_PAYMENT_PREFERENCE in requirements.other_preferences:
        summary += " Prefers the lowest possible down payment without a numeric maximum."
    compared = [value for value in compared_property_ids if value]
    if compared:
        summary += f" Compared {', '.join(compared[:3])}."
    viewed = list(dict.fromkeys(value for value in viewed_property_ids if value))
    if viewed:
        summary += f" Viewed {', '.join(viewed[:5])}."
    saved = list(dict.fromkeys(value for value in saved_property_ids if value))
    if saved:
        summary += f" Saved properties: {', '.join(saved[:10])}."
    if selected_project_id:
        summary += f" Browsed project {selected_project_id}."
    if interested_property:
        summary += f" Expressed interest in {interested_property.property_id} ({interested_property.title})."
    messages = [" ".join(value.split()) for value in conversation_messages if value.strip()]
    if messages:
        summary += f" Recent customer context: {' | '.join(messages[-3:])[:500]}."
    return summary


class LeadService:
    def __init__(self, repository: InventoryRepository, notifier: EmailNotifier):
        self.repository = repository
        self.notifier = notifier

    def submit(
        self,
        *,
        name: str,
        phone: str,
        preferred_contact_time: str,
        requirements: Requirements,
        interested_property: Property | None,
        match_result: MatchResult | None,
        compared_property_ids: Iterable[str] = (),
        viewed_property_ids: Iterable[str] = (),
        saved_property_ids: Iterable[str] = (),
        selected_project_id: str | None = None,
        conversation_messages: Iterable[str] = (),
    ) -> LeadSubmissionResult:
        if not name.strip():
            raise ValueError("Please enter your name.")
        if not valid_phone(phone):
            raise ValueError("Please enter a valid phone number.")
        date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
        lead_id = f"LEAD-{date_prefix}-{uuid.uuid4().hex[:8].upper()}"
        summary = build_conversation_summary(
            requirements,
            interested_property,
            compared_property_ids,
            viewed_property_ids,
            saved_property_ids,
            selected_project_id,
            conversation_messages,
        )
        lead = Lead.new(
            lead_id=lead_id,
            name=name,
            phone=phone,
            requirements=requirements,
            property=interested_property,
            match_score=match_result.score if match_result else None,
            preferred_contact_time=preferred_contact_time,
            conversation_summary=summary,
        )
        try:
            self.repository.save_lead(lead)
        except Exception as exc:
            logger.exception("Lead persistence failed")
            raise LeadSaveError("We could not submit your request right now. Please try again.") from exc

        try:
            delivery = self.notifier.send_new_lead(lead)
        except Exception as exc:
            logger.error(
                "Lead saved but email notifier raised | operation=email_notifier.send_new_lead | exception_type=%s | lead_id=%s",
                type(exc).__name__,
                lead.lead_id,
            )
            delivery = EmailDeliveryResult(
                delivered=False,
                status="email_notifier_failed",
            )

        if isinstance(delivery, EmailDeliveryResult):
            notification_sent = delivery.delivered
            notification_status = delivery.status
        else:
            notification_sent = delivery is True
            notification_status = "sent" if notification_sent else "email_notifier_failed"

        if not notification_sent:
            logger.warning(
                "Lead saved but Gmail notification was not delivered | lead_id=%s | status=%s",
                lead.lead_id,
                notification_status,
            )
        return LeadSubmissionResult(
            lead=lead,
            notification_sent=notification_sent,
            notification_status=notification_status,
        )
