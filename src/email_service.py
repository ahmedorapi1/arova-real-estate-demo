from __future__ import annotations

import base64
from email.mime.text import MIMEText
from typing import Any, Protocol

from src.config import AppConfig
from src.models import Lead
from src.sheets import build_google_credentials
from src.utils import format_egp


def _lead_money(value: float | None) -> str:
    return format_egp(value) if value is not None else "غير محدد"


def build_lead_email_body(lead: Lead) -> str:
    """Build the notification strictly from the persisted, verified lead."""
    interested = lead.interested_property_id or "General enquiry"
    bedrooms = f"{lead.bedrooms}-bedroom" if lead.bedrooms is not None else "غير محدد"
    property_type = lead.desired_property_type or "property"
    return f"""New real estate lead

Name: {lead.name}
Phone: {lead.phone}

Budget: {_lead_money(lead.budget)}
Maximum Down Payment: {_lead_money(lead.max_down_payment)}
Looking For: {bedrooms} {property_type}
Preferred Location: {lead.desired_location or 'غير محدد'}
Interested Property: {interested}

Customer Summary:
{lead.conversation_summary}

Preferred Contact Time:
{lead.preferred_contact_time or 'Not specified'}
"""


class EmailNotifier(Protocol):
    def send_new_lead(self, lead: Lead) -> None: ...


class NullEmailNotifier:
    def send_new_lead(self, lead: Lead) -> None:
        return None


class GmailEmailNotifier:
    GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.send"

    def __init__(
        self,
        *,
        raw_credentials: str,
        sender: str,
        recipient: str,
        service: Any | None = None,
    ):
        self.sender = sender
        self.recipient = recipient
        if service is not None:
            self.service = service
        else:
            from googleapiclient.discovery import build

            credentials = build_google_credentials(raw_credentials, [self.GMAIL_SCOPE])
            self.service = build("gmail", "v1", credentials=credentials, cache_discovery=False)

    def send_new_lead(self, lead: Lead) -> None:
        interested = lead.interested_property_id or "General enquiry"
        body = build_lead_email_body(lead)
        message = MIMEText(body, "plain", "utf-8")
        message["To"] = self.recipient
        message["From"] = self.sender
        message["Subject"] = f"New Qualified Lead — {interested}"
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        self.service.users().messages().send(userId="me", body={"raw": raw}).execute()


def make_email_notifier(config: AppConfig) -> EmailNotifier:
    if not (config.google_credentials_json and config.gmail_sender and config.brand.company_email):
        return NullEmailNotifier()
    return GmailEmailNotifier(
        raw_credentials=config.google_credentials_json,
        sender=config.gmail_sender,
        recipient=config.brand.company_email,
    )
