from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from email.mime.text import MIMEText
from typing import Any, Protocol

from src.config import AppConfig
from src.models import Lead
from src.sheets import build_google_credentials
from src.utils import format_egp, get_logger



def _get_gmail_logger() -> logging.Logger:
    gmail_logger = get_logger(__name__)
    handler_name = "aqarflow-gmail-console"
    if not any(handler.get_name() == handler_name for handler in gmail_logger.handlers):
        console_handler = logging.StreamHandler()
        console_handler.set_name(handler_name)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        gmail_logger.addHandler(console_handler)
    return gmail_logger


logger = _get_gmail_logger()
GMAIL_SEND_OPERATION = "gmail.users.messages.send"


@dataclass(frozen=True)
class EmailDeliveryResult:
    delivered: bool
    status: str


def _safe_log_value(value: object, fallback: str = "not_configured") -> str:
    cleaned = " ".join(str(value or "").split())[:254]
    return cleaned or fallback


def _gmail_send_failure_status(exc: Exception) -> str:
    exception_type = type(exc).__name__
    if exception_type == "RefreshError":
        return "oauth_refresh_failed"

    status = getattr(getattr(exc, "resp", None), "status", None)
    message = str(exc).lower()
    if status == 403 and any(
        marker in message
        for marker in (
            "insufficient authentication scopes",
            "insufficientpermissions",
            "insufficient permission",
            "insufficient_scope",
        )
    ):
        return "insufficient_gmail_scope"
    if status == 403 and any(
        marker in message
        for marker in (
            "accessnotconfigured",
            "api has not been used",
            "gmail api has not been used",
            "disabled",
        )
    ):
        return "gmail_api_disabled_or_permission_denied"
    if status in {401, 403}:
        return "gmail_permission_denied"
    return "gmail_api_send_failed"


def _gmail_configuration_failure_status(exc: Exception) -> str:
    if isinstance(exc, json.JSONDecodeError):
        return "malformed_credentials_json"
    if isinstance(exc, FileNotFoundError):
        return "credentials_file_not_found"
    return "invalid_gmail_credentials"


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
    def send_new_lead(self, lead: Lead) -> EmailDeliveryResult | bool: ...


class NullEmailNotifier:
    def __init__(self, *, status: str = "not_configured", recipient: str = ""):
        self.status = status
        self.recipient = recipient

    def send_new_lead(self, lead: Lead) -> EmailDeliveryResult:
        logger.warning(
            "Gmail send skipped | operation=%s | reason=%s | recipient=%s | lead_id=%s",
            GMAIL_SEND_OPERATION,
            self.status,
            _safe_log_value(self.recipient),
            _safe_log_value(lead.lead_id),
        )
        return EmailDeliveryResult(delivered=False, status=self.status)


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

    def send_new_lead(self, lead: Lead) -> EmailDeliveryResult:
        interested = lead.interested_property_id or "General enquiry"
        body = build_lead_email_body(lead)
        message = MIMEText(body, "plain", "utf-8")
        message["To"] = self.recipient
        message["From"] = self.sender
        message["Subject"] = f"New Qualified Lead — {interested}"
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        safe_recipient = _safe_log_value(self.recipient)
        safe_lead_id = _safe_log_value(lead.lead_id)
        logger.info(
            "Gmail send started | operation=%s | recipient=%s | lead_id=%s",
            GMAIL_SEND_OPERATION,
            safe_recipient,
            safe_lead_id,
        )
        try:
            self.service.users().messages().send(
                userId="me", body={"raw": raw}
            ).execute()
        except Exception as exc:
            status = _gmail_send_failure_status(exc)
            logger.error(
                "Gmail send failed | operation=%s | exception_type=%s | reason=%s | recipient=%s | lead_id=%s",
                GMAIL_SEND_OPERATION,
                type(exc).__name__,
                status,
                safe_recipient,
                safe_lead_id,
            )
            return EmailDeliveryResult(delivered=False, status=status)

        logger.info(
            "Gmail send succeeded | operation=%s | recipient=%s | lead_id=%s",
            GMAIL_SEND_OPERATION,
            safe_recipient,
            safe_lead_id,
        )
        return EmailDeliveryResult(delivered=True, status="sent")


def make_email_notifier(config: AppConfig) -> EmailNotifier:
    missing = [
        name
        for name, value in (
            ("GOOGLE_CREDENTIALS_JSON", config.google_credentials_json),
            ("GMAIL_SENDER", config.gmail_sender),
            ("COMPANY_EMAIL", config.brand.company_email),
        )
        if not value
    ]
    recipient = config.brand.company_email
    if missing:
        logger.warning(
            "Gmail notifications not configured | missing=%s | recipient=%s",
            ",".join(missing),
            _safe_log_value(recipient),
        )
        return NullEmailNotifier(status="not_configured", recipient=recipient)

    logger.info(
        "Gmail credentials configured | credential_source=GOOGLE_CREDENTIALS_JSON | recipient=%s",
        _safe_log_value(recipient),
    )
    try:
        return GmailEmailNotifier(
            raw_credentials=config.google_credentials_json,
            sender=config.gmail_sender,
            recipient=recipient,
        )
    except Exception as exc:
        status = _gmail_configuration_failure_status(exc)
        logger.error(
            "Gmail configuration failed | operation=gmail.client.initialize | exception_type=%s | reason=%s | recipient=%s",
            type(exc).__name__,
            status,
            _safe_log_value(recipient),
        )
        return NullEmailNotifier(status=status, recipient=recipient)
