"""Deterministic PDF export for the anonymous Saved Properties shortlist."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from io import BytesIO
import re
from typing import Callable, Mapping, Sequence
from urllib.request import Request, urlopen

from PIL import Image as PillowImage
from PIL import ImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    Image,
    KeepTogether,
    LongTable,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from src.config import BrandConfig
from src.models import Project, Property


ImageLoader = Callable[[str], bytes | None]

NAVY = colors.HexColor("#0F172A")
GOLD = colors.HexColor("#C9A55C")
OFF_WHITE = colors.HexColor("#F8F6F2")
CHARCOAL = colors.HexColor("#252A34")
MUTED = colors.HexColor("#667085")
LINE = colors.HexColor("#DED9D0")


@dataclass(frozen=True)
class _PdfContext:
    brand: BrandConfig
    generated_date: date


class _UncompressedCanvas(Canvas):
    """Keep text streams inspectable while images retain their own compression."""

    def __init__(self, *args, **kwargs):  # noqa: ANN002, ANN003
        kwargs["pageCompression"] = 0
        super().__init__(*args, **kwargs)


class _ImagePlaceholder(Flowable):
    def __init__(self, width: float, height: float, label: str = "Image unavailable"):
        super().__init__()
        self.width = width
        self.height = height
        self.label = label

    def draw(self) -> None:
        self.canv.setFillColor(OFF_WHITE)
        self.canv.roundRect(0, 0, self.width, self.height, 7, fill=1, stroke=0)
        self.canv.setStrokeColor(LINE)
        self.canv.roundRect(0, 0, self.width, self.height, 7, fill=0, stroke=1)
        self.canv.setFillColor(MUTED)
        self.canv.setFont("Helvetica", 10)
        self.canv.drawCentredString(self.width / 2, self.height / 2 - 4, self.label)


def _as_date(value: datetime | date | None) -> date:
    if value is None:
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    return value


def saved_properties_pdf_filename(
    company_config: BrandConfig,
    generated_at: datetime | date | None = None,
) -> str:
    """Return a predictable filesystem-safe download filename."""

    company = company_config.short_name or company_config.company_name or "AqarFlow"
    safe_company = re.sub(r"[^A-Za-z0-9_-]+", "_", company).strip("_-")
    safe_company = safe_company[:60] or "AqarFlow"
    return f"{safe_company}_Saved_Properties_{_as_date(generated_at).isoformat()}.pdf"


def _download_image(url: str) -> bytes | None:
    if not url or not url.lower().startswith(("http://", "https://")):
        return None
    request = Request(url, headers={"User-Agent": "AqarFlow-PDF/1.0"})
    with urlopen(request, timeout=4) as response:  # noqa: S310 - URLs originate in inventory.
        data = response.read(6 * 1024 * 1024 + 1)
    return data if len(data) <= 6 * 1024 * 1024 else None


def _prepared_image(
    image_url: str,
    image_loader: ImageLoader,
    width: float,
    height: float,
    *,
    cover: bool,
) -> Flowable:
    try:
        raw = image_loader(image_url) if image_url else None
        if not raw:
            raise ValueError("No image data")
        with PillowImage.open(BytesIO(raw)) as source:
            source.load()
            source = source.convert("RGB")
            pixel_size = (max(1, int(width * 2)), max(1, int(height * 2)))
            if cover:
                processed = ImageOps.fit(source, pixel_size, method=PillowImage.Resampling.LANCZOS)
            else:
                processed = source.copy()
                processed.thumbnail(pixel_size, PillowImage.Resampling.LANCZOS)
            output = BytesIO()
            processed.save(output, format="JPEG", quality=80, optimize=True)
            output.seek(0)
            if cover:
                return Image(output, width=width, height=height)
            ratio = min(width / processed.width, height / processed.height)
            return Image(output, width=processed.width * ratio, height=processed.height * ratio)
    except Exception:  # Images are optional and must never block export.
        return _ImagePlaceholder(width, height)


def _money(value: float | int | None) -> str:
    return f"{value:,.0f} EGP" if value not in (None, 0) else "-"


def _number(value: float | int | None, suffix: str = "") -> str:
    if value in (None, 0):
        return "-"
    numeric = float(value)
    rendered = f"{numeric:,.0f}" if numeric.is_integer() else f"{numeric:,.1f}"
    return f"{rendered}{suffix}"


def _installment(property_: Property) -> str:
    if not property_.installment_amount:
        return "-"
    frequency = property_.installment_frequency or "installment"
    duration = f" for {property_.installment_years:g} years" if property_.installment_years else ""
    return f"{_money(property_.installment_amount)} / {frequency}{duration}"


def _status_palette(status: str) -> tuple[colors.Color, colors.Color, str | None]:
    normalized = (status or "Unknown").strip().lower()
    if normalized == "available":
        return colors.HexColor("#DDF4E8"), colors.HexColor("#176B45"), None
    if normalized == "reserved":
        return (
            colors.HexColor("#FFF1CC"),
            colors.HexColor("#8A5A00"),
            "This property is currently reserved. Availability may change.",
        )
    if normalized == "sold":
        return (
            colors.HexColor("#FDE3E3"),
            colors.HexColor("#A32424"),
            "This property is sold and is retained here for shortlist reference.",
        )
    return OFF_WHITE, CHARCOAL, "Please confirm the current availability of this property."


def _styles() -> dict[str, ParagraphStyle]:
    sample = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle(
            "Brand",
            parent=sample["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=NAVY,
            spaceAfter=0,
        ),
        "cover_title": ParagraphStyle(
            "CoverTitle",
            parent=sample["Title"],
            fontName="Helvetica-Bold",
            fontSize=30,
            leading=35,
            textColor=NAVY,
            alignment=TA_LEFT,
            spaceAfter=9,
        ),
        "subtitle": ParagraphStyle(
            "Subtitle",
            parent=sample["BodyText"],
            fontName="Helvetica",
            fontSize=11,
            leading=16,
            textColor=MUTED,
        ),
        "property_title": ParagraphStyle(
            "PropertyTitle",
            parent=sample["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=NAVY,
            spaceAfter=4,
        ),
        "project": ParagraphStyle(
            "Project",
            parent=sample["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=14,
            textColor=GOLD,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=sample["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=CHARCOAL,
        ),
        "small": ParagraphStyle(
            "Small",
            parent=sample["BodyText"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=9.5,
            textColor=CHARCOAL,
        ),
        "small_bold": ParagraphStyle(
            "SmallBold",
            parent=sample["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=NAVY,
        ),
        "small_white": ParagraphStyle(
            "SmallWhite",
            parent=sample["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=colors.white,
        ),
        "section": ParagraphStyle(
            "Section",
            parent=sample["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=NAVY,
            spaceAfter=8,
        ),
        "center": ParagraphStyle(
            "Center",
            parent=sample["BodyText"],
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=NAVY,
        ),
    }


def _project_map(projects: Mapping[str, Project] | Sequence[Project] | None) -> Mapping[str, Project]:
    if projects is None:
        return {}
    if isinstance(projects, Mapping):
        return projects
    return {project.project_id: project for project in projects}


def _footer(canvas: Canvas, doc: BaseDocTemplate, context: _PdfContext) -> None:
    canvas.saveState()
    width, _ = doc.pagesize
    canvas.setStrokeColor(LINE)
    canvas.line(doc.leftMargin, 14 * mm, width - doc.rightMargin, 14 * mm)
    contact = " | ".join(
        value
        for value in (
            context.brand.company_email,
            context.brand.phone,
            context.brand.location,
        )
        if value
    )
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(doc.leftMargin, 9.5 * mm, contact or context.brand.company_name)
    canvas.drawRightString(width - doc.rightMargin, 9.5 * mm, f"Page {canvas.getPageNumber()}")
    canvas.setTitle(f"{context.brand.company_name} - Saved Properties")
    canvas.setAuthor(context.brand.company_name)
    canvas.restoreState()


def _brand_header(
    context: _PdfContext,
    styles: Mapping[str, ParagraphStyle],
    image_loader: ImageLoader,
) -> Table:
    logo: Flowable
    if context.brand.logo_url:
        logo = _prepared_image(
            context.brand.logo_url,
            image_loader,
            0.9 * inch,
            0.48 * inch,
            cover=False,
        )
    else:
        logo = _ImagePlaceholder(0.9 * inch, 0.48 * inch, context.brand.short_name[:8])
    name = Paragraph(escape(context.brand.company_name), styles["brand"])
    table = Table([[logo, name]], colWidths=[1.08 * inch, 5.8 * inch], rowHeights=[0.58 * inch])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def _property_story(
    property_: Property,
    project: Project | None,
    score: int | None,
    styles: Mapping[str, ParagraphStyle],
    image_loader: ImageLoader,
) -> list[Flowable]:
    status = property_.status or "Unknown"
    status_bg, status_text, status_alert = _status_palette(status)
    story: list[Flowable] = [
        _prepared_image(
            property_.cover_image_url,
            image_loader,
            7.08 * inch,
            2.45 * inch,
            cover=True,
        ),
        Spacer(1, 0.18 * inch),
    ]

    status_badge = Table(
        [[Paragraph(escape(status.upper()), styles["small_bold"])]],
        colWidths=[1.05 * inch],
        rowHeights=[0.28 * inch],
    )
    status_badge.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), status_bg),
                ("TEXTCOLOR", (0, 0), (-1, -1), status_text),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.5, status_text),
                ("ROUNDEDCORNERS", [5]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    score_text = f"Match score: {score}%" if score is not None else ""
    heading = Table(
        [[Paragraph(escape(property_.title or property_.property_id), styles["property_title"]), status_badge]],
        colWidths=[5.78 * inch, 1.3 * inch],
    )
    heading.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(heading)

    project_line = " | ".join(
        part
        for part in (
            project.project_name if project else "",
            property_.location,
            property_.property_id,
            score_text,
        )
        if part
    )
    if project_line:
        story.extend([Paragraph(escape(project_line), styles["project"]), Spacer(1, 0.12 * inch)])
    if status_alert:
        alert = Table([[Paragraph(escape(status_alert), styles["body"])]], colWidths=[7.08 * inch])
        alert.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), status_bg),
                    ("BOX", (0, 0), (-1, -1), 0.5, status_text),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.extend([alert, Spacer(1, 0.12 * inch)])

    highlights = [
        ("Price", _money(property_.price)),
        ("Area", _number(property_.area_m2, " m2")),
        ("Bedrooms", _number(property_.bedrooms)),
    ]
    highlight_cells = [
        Paragraph(f"<b>{escape(label)}</b><br/>{escape(value)}", styles["center"])
        for label, value in highlights
    ]
    highlight_table = Table([highlight_cells], colWidths=[2.36 * inch] * 3, rowHeights=[0.68 * inch])
    highlight_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), OFF_WHITE),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.extend([highlight_table, Spacer(1, 0.14 * inch)])

    fields = [
        ("Type", property_.property_type),
        ("Bathrooms", _number(property_.bathrooms)),
        ("Down payment", _money(property_.down_payment)),
        ("Installment", _installment(property_)),
        ("Installment duration", _number(property_.installment_years, " years")),
        ("Delivery", property_.delivery_date or "-"),
        ("Finishing", property_.finishing or "-"),
        ("Status", status),
    ]
    rows: list[list[Flowable]] = []
    for index in range(0, len(fields), 2):
        left_label, left_value = fields[index]
        right_label, right_value = fields[index + 1]
        rows.append(
            [
                Paragraph(escape(left_label), styles["small_bold"]),
                Paragraph(escape(str(left_value or "-")), styles["body"]),
                Paragraph(escape(right_label), styles["small_bold"]),
                Paragraph(escape(str(right_value or "-")), styles["body"]),
            ]
        )
    details = Table(rows, colWidths=[1.12 * inch, 2.18 * inch, 1.28 * inch, 2.5 * inch])
    details.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, OFF_WHITE]),
                ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(details)
    return story


def _comparison_table(
    properties: Sequence[Property],
    styles: Mapping[str, ParagraphStyle],
) -> LongTable:
    headings = [
        "Property",
        "Location",
        "Price",
        "Area",
        "Beds",
        "Baths",
        "Down payment",
        "Installment plan",
        "Delivery",
        "Status",
    ]
    rows: list[list[Paragraph]] = [
        [Paragraph(escape(heading), styles["small_white"]) for heading in headings]
    ]
    for property_ in properties:
        values = [
            property_.title or property_.property_id,
            property_.location or "-",
            _money(property_.price),
            _number(property_.area_m2, " m2"),
            _number(property_.bedrooms),
            _number(property_.bathrooms),
            _money(property_.down_payment),
            _installment(property_),
            property_.delivery_date or "-",
            property_.status or "Unknown",
        ]
        rows.append([Paragraph(escape(str(value)), styles["small"]) for value in values])

    table = LongTable(
        rows,
        repeatRows=1,
        colWidths=[
            1.42 * inch,
            1.05 * inch,
            0.88 * inch,
            0.55 * inch,
            0.43 * inch,
            0.43 * inch,
            0.94 * inch,
            1.44 * inch,
            0.78 * inch,
            0.66 * inch,
        ],
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, OFF_WHITE]),
                ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def generate_saved_properties_pdf(
    properties: Sequence[Property],
    company_config: BrandConfig,
    generated_at: datetime | date | None = None,
    *,
    projects: Mapping[str, Project] | Sequence[Project] | None = None,
    match_scores: Mapping[str, int] | None = None,
    image_loader: ImageLoader | None = None,
) -> bytes:
    """Build an in-memory branded shortlist PDF from current property records."""

    current_properties = list(properties)
    if not current_properties:
        raise ValueError("At least one saved property is required for PDF export.")

    context = _PdfContext(company_config, _as_date(generated_at))
    project_by_id = _project_map(projects)
    scores = match_scores or {}
    load_image = image_loader or _download_image
    image_urls = list(
        dict.fromkeys(
            url
            for url in (
                company_config.logo_url,
                *(property_.cover_image_url for property_ in current_properties),
            )
            if url
        )
    )

    def safe_load(url: str) -> bytes | None:
        try:
            return load_image(url)
        except Exception:
            return None

    if len(image_urls) > 1:
        with ThreadPoolExecutor(max_workers=min(6, len(image_urls))) as executor:
            image_cache = dict(zip(image_urls, executor.map(safe_load, image_urls), strict=True))
    else:
        image_cache = {url: safe_load(url) for url in image_urls}

    def cached_image(url: str) -> bytes | None:
        return image_cache.get(url)

    styles = _styles()

    output = BytesIO()
    portrait_size = A4
    comparison_size = landscape(A4)
    margins = dict(leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=20 * mm)
    document = BaseDocTemplate(
        output,
        pagesize=portrait_size,
        title=f"{company_config.company_name} - Saved Properties",
        author=company_config.company_name,
        **margins,
    )
    portrait_frame = Frame(
        document.leftMargin,
        document.bottomMargin,
        portrait_size[0] - document.leftMargin - document.rightMargin,
        portrait_size[1] - document.topMargin - document.bottomMargin,
        id="portrait-frame",
        showBoundary=0,
    )
    comparison_frame = Frame(
        document.leftMargin,
        document.bottomMargin,
        comparison_size[0] - document.leftMargin - document.rightMargin,
        comparison_size[1] - document.topMargin - document.bottomMargin,
        id="comparison-frame",
        showBoundary=0,
    )
    document.addPageTemplates(
        [
            PageTemplate(
                id="portrait",
                pagesize=portrait_size,
                frames=[portrait_frame],
                onPage=lambda canvas, doc: _footer(canvas, doc, context),
            ),
            PageTemplate(
                id="comparison",
                pagesize=comparison_size,
                frames=[comparison_frame],
                onPage=lambda canvas, doc: _footer(canvas, doc, context),
            ),
        ]
    )

    available_count = sum((property_.status or "").lower() == "available" for property_ in current_properties)
    unavailable_count = len(current_properties) - available_count
    summary_text = f"{len(current_properties)} saved propert{'y' if len(current_properties) == 1 else 'ies'}"
    if unavailable_count:
        summary_text += f" | {unavailable_count} currently reserved, sold, or unconfirmed"

    story: list[Flowable] = [
        _brand_header(context, styles, cached_image),
        Spacer(1, 0.75 * inch),
        Paragraph("Your Saved Properties", styles["cover_title"]),
        Paragraph(
            "A curated shortlist generated from the latest AqarFlow inventory.",
            styles["subtitle"],
        ),
        Spacer(1, 0.35 * inch),
        Table(
            [
                [Paragraph("Generated", styles["small_bold"]), Paragraph(context.generated_date.isoformat(), styles["body"])],
                [Paragraph("Shortlist", styles["small_bold"]), Paragraph(escape(summary_text), styles["body"])],
            ],
            colWidths=[1.25 * inch, 5.2 * inch],
            style=TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), OFF_WHITE),
                    ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 9),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            ),
        ),
        Spacer(1, 0.55 * inch),
        Paragraph(
            "Prices, payment plans, delivery dates, and availability are indicative and should be reconfirmed before making a decision.",
            styles["subtitle"],
        ),
    ]

    for property_ in current_properties:
        story.extend([NextPageTemplate("portrait"), PageBreak()])
        story.extend(
            _property_story(
                property_,
                project_by_id.get(property_.project_id),
                scores.get(property_.property_id),
                styles,
                cached_image,
            )
        )

    story.extend(
        [
            NextPageTemplate("comparison"),
            PageBreak(),
            Paragraph("Quick Comparison", styles["section"]),
            Paragraph(
                "Compare the current shortlist at a glance. Reserved and sold properties remain clearly identified.",
                styles["subtitle"],
            ),
            Spacer(1, 0.18 * inch),
            _comparison_table(current_properties, styles),
        ]
    )

    document.build(story, canvasmaker=_UncompressedCanvas)
    return output.getvalue()
