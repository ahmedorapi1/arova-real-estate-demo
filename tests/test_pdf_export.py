from __future__ import annotations

from dataclasses import replace
from datetime import date
from io import BytesIO
import re

from PIL import Image
import pytest

from src.config import BrandConfig, get_config
from src.email_service import GmailEmailNotifier
from src.pdf_export import generate_saved_properties_pdf, saved_properties_pdf_filename
from src.saved_properties import resolve_saved_properties
from src.sheets import DemoCsvRepository


GENERATED_ON = date(2026, 8, 25)


def _no_image(_url: str) -> None:
    return None


def _pdf_text(pdf_bytes: bytes) -> str:
    return pdf_bytes.decode("latin-1", errors="ignore")


def _page_count(pdf_bytes: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf_bytes))


def _jpeg_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (640, 360), "#C9A55C").save(output, format="JPEG", quality=80)
    return output.getvalue()


def test_single_property_export_is_a_valid_branded_pdf(properties, projects) -> None:
    brand = get_config().brand
    property_ = properties[0]

    pdf_bytes = generate_saved_properties_pdf(
        [property_],
        brand,
        GENERATED_ON,
        projects=projects,
        match_scores={property_.property_id: 92},
        image_loader=_no_image,
    )
    text = _pdf_text(pdf_bytes)

    assert pdf_bytes.startswith(b"%PDF-")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")
    assert len(pdf_bytes) > 5_000
    assert brand.company_name in text
    assert "Your Saved Properties" in text
    assert GENERATED_ON.isoformat() in text
    assert property_.title in text
    assert property_.location in text
    assert "Match score: 92%" in text
    assert "Quick Comparison" in text


def test_multiple_properties_appear_in_property_sections_and_comparison(properties, projects) -> None:
    selected = properties[:3]
    pdf_bytes = generate_saved_properties_pdf(
        selected,
        get_config().brand,
        GENERATED_ON,
        projects=projects,
        image_loader=_no_image,
    )
    text = _pdf_text(pdf_bytes)

    for property_ in selected:
        assert text.count(property_.title) >= 2
    assert "Price" in text
    assert "Down payment" in text
    assert "Installment plan" in text
    assert _page_count(pdf_bytes) >= len(selected) + 2


def test_reserved_and_sold_properties_are_included_with_clear_alerts(properties, projects) -> None:
    reserved = next(item for item in properties if item.status == "Reserved")
    sold = next(item for item in properties if item.status == "Sold")

    pdf_bytes = generate_saved_properties_pdf(
        [reserved, sold],
        get_config().brand,
        GENERATED_ON,
        projects=projects,
        image_loader=_no_image,
    )
    text = _pdf_text(pdf_bytes)

    assert reserved.title in text
    assert sold.title in text
    assert "currently reserved" in text
    assert "is sold and is retained" in text


def test_missing_optional_fields_do_not_break_export(properties) -> None:
    sparse = replace(
        properties[0],
        project_id="UNKNOWN",
        location="",
        bathrooms=0,
        down_payment=0,
        installment_amount=0,
        installment_years=0,
        delivery_date="",
        finishing="",
        cover_image_url="",
    )

    pdf_bytes = generate_saved_properties_pdf(
        [sparse],
        get_config().brand,
        GENERATED_ON,
        image_loader=_no_image,
    )

    assert pdf_bytes.startswith(b"%PDF-")
    assert sparse.title in _pdf_text(pdf_bytes)


@pytest.mark.parametrize(
    "image_loader",
    [
        lambda _url: b"not-an-image",
        lambda _url: (_ for _ in ()).throw(TimeoutError("timed out")),
    ],
    ids=["broken-image", "timeout"],
)
def test_broken_or_timed_out_images_fall_back_without_blocking(properties, image_loader) -> None:
    pdf_bytes = generate_saved_properties_pdf(
        [properties[0]],
        get_config().brand,
        GENERATED_ON,
        image_loader=image_loader,
    )

    assert pdf_bytes.startswith(b"%PDF-")
    assert "Image unavailable" in _pdf_text(pdf_bytes)


def test_mocked_cover_image_is_embedded(properties) -> None:
    calls: list[str] = []

    def loader(url: str) -> bytes:
        calls.append(url)
        return _jpeg_bytes()

    pdf_bytes = generate_saved_properties_pdf(
        [properties[0]],
        get_config().brand,
        GENERATED_ON,
        image_loader=loader,
    )

    assert calls == [properties[0].cover_image_url]
    assert b"/Subtype /Image" in pdf_bytes


def test_unknown_saved_ids_are_skipped_before_export(properties) -> None:
    resolved, missing = resolve_saved_properties(
        [properties[0].property_id, "MISSING-PROPERTY"],
        properties,
    )

    pdf_bytes = generate_saved_properties_pdf(
        resolved,
        get_config().brand,
        GENERATED_ON,
        image_loader=_no_image,
    )
    text = _pdf_text(pdf_bytes)

    assert missing == ["MISSING-PROPERTY"]
    assert properties[0].title in text
    assert "MISSING-PROPERTY" not in text


def test_many_properties_create_a_readable_multipage_pdf(properties, projects) -> None:
    seed = properties[0]
    many = [
        replace(seed, property_id=f"PDF-{index:02d}", title=f"Shortlist Property {index:02d}")
        for index in range(1, 19)
    ]

    pdf_bytes = generate_saved_properties_pdf(
        many,
        get_config().brand,
        GENERATED_ON,
        projects=projects,
        image_loader=_no_image,
    )
    text = _pdf_text(pdf_bytes)

    assert _page_count(pdf_bytes) >= 20
    assert "Shortlist Property 01" in text
    assert "Shortlist Property 18" in text
    assert text.count("Quick Comparison") == 1


def test_filename_is_sanitized_and_uses_company_short_name() -> None:
    base = get_config().brand
    brand = BrandConfig(
        company_name=base.company_name,
        short_name="N&K / Cairo!",
        logo_url=base.logo_url,
        company_email=base.company_email,
        phone=base.phone,
        location=base.location,
        description=base.description,
        page_title=base.page_title,
        primary_color=base.primary_color,
        accent_color=base.accent_color,
    )

    assert saved_properties_pdf_filename(brand, GENERATED_ON) == (
        "N_K_Cairo_Saved_Properties_2026-08-25.pdf"
    )


def test_empty_export_is_rejected() -> None:
    with pytest.raises(ValueError, match="At least one saved property"):
        generate_saved_properties_pdf(
            [],
            get_config().brand,
            GENERATED_ON,
            image_loader=_no_image,
        )


def test_pdf_generation_has_no_lead_email_sheet_or_llm_side_effects(
    monkeypatch,
    properties,
) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unrelated integration was called during PDF generation")

    monkeypatch.setattr(DemoCsvRepository, "save_lead", forbidden)
    monkeypatch.setattr(GmailEmailNotifier, "send_new_lead", forbidden)
    monkeypatch.setattr("src.llm.extract_requirements", forbidden)

    pdf_bytes = generate_saved_properties_pdf(
        [properties[0]],
        get_config().brand,
        GENERATED_ON,
        image_loader=_no_image,
    )

    assert pdf_bytes.startswith(b"%PDF-")
