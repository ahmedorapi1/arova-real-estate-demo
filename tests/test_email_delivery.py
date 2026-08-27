from __future__ import annotations

import csv
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.config import get_config
from src.email_service import (
    EmailDeliveryResult,
    GmailEmailNotifier,
    NullEmailNotifier,
    _gmail_send_failure_status,
    logger,
    make_email_notifier,
)
from src.i18n import t
from src.models import Lead
from src.sheets import DemoCsvRepository


APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def sample_lead() -> Lead:
    return Lead(
        "L1",
        "now",
        "Ahmed",
        "01000000000",
        None,
        None,
        "Apartment",
        "",
        3,
        "",
        "",
        "P006",
        "PRJ002",
        None,
        "New",
        "Customer is looking for a 3-bedroom apartment.",
    )


class FakeGmailRequest:
    def __init__(self, *, response=None, error: Exception | None = None):
        self.response = response or {"id": "message-id"}
        self.error = error

    def execute(self):
        if self.error:
            raise self.error
        return self.response


class FakeGmailService:
    def __init__(self, *, error: Exception | None = None):
        self.error = error
        self.send_kwargs = None

    def users(self):
        return self

    def messages(self):
        return self

    def send(self, **kwargs):
        self.send_kwargs = kwargs
        return FakeGmailRequest(error=self.error)


class FakeGmailHttpError(Exception):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.resp = SimpleNamespace(status=status)


def test_gmail_logger_has_streamlit_cloud_console_handler() -> None:
    assert any(
        handler.get_name() == "aqarflow-gmail-console"
        for handler in logger.handlers
    )


def test_successful_gmail_send_returns_success_and_logs_confirmation(caplog) -> None:
    service = FakeGmailService()
    notifier = GmailEmailNotifier(
        raw_credentials="unused-with-injected-service",
        sender="sender@example.com",
        recipient="sales@example.com",
        service=service,
    )
    caplog.set_level(logging.INFO, logger="src.email_service")

    result = notifier.send_new_lead(sample_lead())

    assert result == EmailDeliveryResult(delivered=True, status="sent")
    assert service.send_kwargs["userId"] == "me"
    assert "Gmail send started" in caplog.text
    assert "Gmail send succeeded" in caplog.text
    assert "Gmail send failed" not in caplog.text


def test_gmail_api_failure_returns_failure_and_logs_safe_diagnostics(caplog) -> None:
    secret_sentinel = "ACCESS-TOKEN-MUST-NOT-APPEAR"
    error = FakeGmailHttpError(
        f"Request failed: insufficient authentication scopes {secret_sentinel}",
        status=403,
    )
    notifier = GmailEmailNotifier(
        raw_credentials="unused-with-injected-service",
        sender="sender@example.com",
        recipient="sales@example.com",
        service=FakeGmailService(error=error),
    )
    caplog.set_level(logging.INFO, logger="src.email_service")

    result = notifier.send_new_lead(sample_lead())

    assert result == EmailDeliveryResult(
        delivered=False,
        status="insufficient_gmail_scope",
    )
    assert "Gmail send started" in caplog.text
    assert "Gmail send failed" in caplog.text
    assert "operation=gmail.users.messages.send" in caplog.text
    assert "exception_type=FakeGmailHttpError" in caplog.text
    assert "recipient=sales@example.com" in caplog.text
    assert "Gmail send succeeded" not in caplog.text
    assert secret_sentinel not in caplog.text


def test_missing_gmail_configuration_never_reports_success(caplog) -> None:
    config = SimpleNamespace(
        google_credentials_json="",
        gmail_sender="",
        brand=SimpleNamespace(company_email="sales@example.com"),
    )
    caplog.set_level(logging.INFO, logger="src.email_service")

    notifier = make_email_notifier(config)
    result = notifier.send_new_lead(sample_lead())

    assert isinstance(notifier, NullEmailNotifier)
    assert result == EmailDeliveryResult(delivered=False, status="not_configured")
    assert "Gmail notifications not configured" in caplog.text
    assert "Gmail send skipped" in caplog.text
    assert "Gmail send succeeded" not in caplog.text


def test_malformed_inline_json_is_diagnosed_without_logging_secret(caplog) -> None:
    secret_sentinel = "CLIENT-SECRET-MUST-NOT-APPEAR"
    config = SimpleNamespace(
        google_credentials_json=f'{{"client_secret":"{secret_sentinel}"',
        gmail_sender="sender@example.com",
        brand=SimpleNamespace(company_email="sales@example.com"),
    )
    caplog.set_level(logging.INFO, logger="src.email_service")

    notifier = make_email_notifier(config)

    assert isinstance(notifier, NullEmailNotifier)
    assert notifier.status == "malformed_credentials_json"
    assert "Gmail credentials configured" in caplog.text
    assert "Gmail configuration failed" in caplog.text
    assert "reason=malformed_credentials_json" in caplog.text
    assert secret_sentinel not in caplog.text


def test_runtime_failure_categories_are_distinguishable() -> None:
    RefreshError = type("RefreshError", (Exception,), {})
    assert _gmail_send_failure_status(RefreshError("refresh failed")) == "oauth_refresh_failed"
    assert (
        _gmail_send_failure_status(
            FakeGmailHttpError("Gmail API has not been used and is disabled", 403)
        )
        == "gmail_api_disabled_or_permission_denied"
    )
    assert (
        _gmail_send_failure_status(FakeGmailHttpError("permission denied", 403))
        == "gmail_permission_denied"
    )
    assert (
        _gmail_send_failure_status(RuntimeError("backend unavailable"))
        == "gmail_api_send_failed"
    )


class FailedDeliveryNotifier:
    def __init__(self, status: str):
        self.status = status

    def send_new_lead(self, lead):
        return EmailDeliveryResult(delivered=False, status=self.status)


@pytest.mark.parametrize(
    ("notification_status", "message_kind", "message_key"),
    (
        ("gmail_api_send_failed", "warning", "lead.saved_email_failed"),
        ("not_configured", "info", "lead.saved_email_not_configured"),
    ),
)
def test_ui_reports_saved_lead_without_claiming_unsent_email(
    monkeypatch,
    tmp_path,
    notification_status,
    message_kind,
    message_key,
) -> None:
    root = APP_PATH.parent
    repository = DemoCsvRepository(
        root / "data" / "demo_properties.csv",
        root / "data" / "demo_projects.csv",
        tmp_path / "leads.csv",
    )
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.setattr("src.sheets.make_repository", lambda config: repository)
    monkeypatch.setattr(
        "src.email_service.make_email_notifier",
        lambda config: FailedDeliveryNotifier(notification_status),
    )
    get_config.cache_clear()
    st.cache_resource.clear()
    st.cache_data.clear()

    app = AppTest.from_file(APP_PATH).run(timeout=20)
    interest = next(
        button
        for button in app.button
        if str(button.key).startswith("featured_interest_")
    )
    app = interest.click().run(timeout=20)
    next(item for item in app.text_input if item.label == t("lead.name")).set_value(
        "Ahmed Ali"
    )
    next(item for item in app.text_input if item.label == t("lead.phone")).set_value(
        "01001234567"
    )
    next(item for item in app.checkbox if item.label == t("lead.consent")).set_value(
        True
    )
    submit = next(button for button in app.button if button.label == t("lead.submit"))
    app = submit.click().run(timeout=20)

    assert not app.exception
    assert app.session_state["lead_success"] is True
    assert app.session_state["lead_notification_status"] == notification_status
    assert any(item.value == t(message_key) for item in getattr(app, message_kind))
    assert all(item.value != t("lead.success") for item in app.success)
    with repository.leads_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
