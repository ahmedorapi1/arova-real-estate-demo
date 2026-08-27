from __future__ import annotations

import csv

import pytest

from src.email_service import NullEmailNotifier, build_lead_email_body
from src.leads import LeadSaveError, LeadService, build_conversation_summary, valid_phone
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Lead, Requirements


class FailingNotifier:
    def send_new_lead(self, lead):
        raise RuntimeError("mail service unavailable")


class FailingRepository:
    def __init__(self):
        self.saved = False

    def load_properties(self):
        return []

    def load_projects(self):
        return []

    def save_lead(self, lead):
        raise RuntimeError("sheet write failed")


class RecordingNotifier:
    def __init__(self):
        self.called = False

    def send_new_lead(self, lead):
        self.called = True


def test_phone_validation() -> None:
    assert valid_phone("0100 123 4567")
    assert valid_phone("+20 100 123 4567")
    assert not valid_phone("123")


def test_email_failure_does_not_remove_saved_lead(demo_repository, properties) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    service = LeadService(demo_repository, FailingNotifier())
    result = service.submit(
        name="Ahmed Ali",
        phone="01001234567",
        preferred_contact_time="Evening",
        requirements=Requirements(
            property_type="Apartment", location="New Damietta", budget_max=4_000_000, bedrooms=3
        ),
        interested_property=item,
        match_result=None,
    )
    assert result.notification_sent is False
    with demo_repository.leads_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["interested_property_id"] == "P006"
    assert rows[0]["lead_status"] == "New"


def test_persistence_failure_prevents_notification(properties) -> None:
    notifier = RecordingNotifier()
    item = next(value for value in properties if value.property_id == "P006")
    service = LeadService(FailingRepository(), notifier)
    with pytest.raises(LeadSaveError):
        service.submit(
            name="Ahmed",
            phone="01001234567",
            preferred_contact_time="",
            requirements=Requirements(),
            interested_property=item,
            match_result=None,
        )
    assert notifier.called is False


def test_summary_contains_only_supplied_facts(properties) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    summary = build_conversation_summary(
        Requirements(property_type="Apartment", bedrooms=3, budget_max=4_000_000),
        item,
        ["P006", "P007"],
    )
    assert "3-bedroom apartment" in summary
    assert "P006, P007" in summary
    assert "New Cairo" not in summary


def test_summary_preserves_viewed_project_and_recent_customer_context(properties) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    summary = build_conversation_summary(
        Requirements(property_type="Apartment", bedrooms=3),
        item,
        compared_property_ids=["P007"],
        viewed_property_ids=["P001", "P006", "P001"],
        selected_project_id="PRJ002",
        conversation_messages=["I need three bedrooms", "New Damietta"],
    )
    assert "Viewed P001, P006" in summary
    assert "Browsed project PRJ002" in summary
    assert "I need three bedrooms | New Damietta" in summary


def test_summary_includes_saved_ids_only_after_explicit_lead_submission(properties) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    summary = build_conversation_summary(
        Requirements(property_type="Apartment", location="New Damietta"),
        item,
        saved_property_ids=["P014", "P021", "P014"],
    )
    assert "Saved properties: P014, P021" in summary
    assert "Expressed interest in P006" in summary


def test_summary_does_not_copy_financial_values_from_interested_property(properties) -> None:
    item = next(value for value in properties if value.property_id == "P006")
    summary = build_conversation_summary(
        Requirements(
            property_type="Apartment",
            bedrooms=3,
            other_preferences=(LOWEST_DOWN_PAYMENT_PREFERENCE,),
        ),
        item,
    )

    assert "Prefers the lowest possible down payment without a numeric maximum" in summary
    assert "3,450,000" not in summary
    assert "620,000" not in summary
    assert "25,500" not in summary
    assert "800,000" not in summary


def test_email_marks_missing_financial_values_as_unspecified() -> None:
    lead = Lead(
        "L1",
        "now",
        "A",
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

    body = build_lead_email_body(lead)

    assert "Budget: غير محدد" in body
    assert "Maximum Down Payment: غير محدد" in body
    assert "800,000" not in body
