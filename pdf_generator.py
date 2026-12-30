import os
import tempfile
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import pymupdf
from PIL import Image, ImageDraw, ImageOps
from reportlab.lib.colors import HexColor
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

from config import (
    COVER_TEMPLATE,
    DEFAULT_FIELD_STYLE,
    MANROPE_BOLD_FONT,
    NEWS_COUNT,
    NEWS_HEADLINE_BOXES,
    NEWS_IMAGE_BOXES,
    NEWS_TEMPLATE,
    PDF_WIDTH_INCHES,
    REPORTS,
    TEMPLATE_DIR,
    ZAIN_BOLD_FONT,
)
from arabic_shaping import visual_text_runs
from data_processing import ProcessedRow
from date_rendering import render_dated_template
from news_articles import NewsArticle, fetch_article

MANROPE_FONT_NAME = "NewsManrope"
ZAIN_FONT_NAME = "NewsZain"


def _register_font() -> None:
    for path, name in (
        (MANROPE_BOLD_FONT, MANROPE_FONT_NAME),
        (ZAIN_BOLD_FONT, ZAIN_FONT_NAME),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"News font not found: {path}")
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(path)))


def _point_box(box: tuple[int, int, int, int], scale: float, page_height: float) -> tuple[float, float, float, float]:
    x, top, width, height = box
    return (
        x * scale,
        page_height - (top + height) * scale,
        width * scale,
        height * scale,
    )


def _cover(canvas_page: canvas.Canvas, box: tuple[int, int, int, int], style: dict, scale: float, page_height: float) -> tuple[float, float, float, float]:
    x, y, width, height = _point_box(box, scale, page_height)
    canvas_page.setFillColor(HexColor(style["fill"]))
    canvas_page.rect(x, y, width, height, fill=1, stroke=0)
    return x, y, width, height


def _draw_mixed_centered_string(
    canvas_page: canvas.Canvas,
    text: str,
    center_x: float,
    baseline: float,
    font_size: float,
) -> None:
    runs = visual_text_runs(
        text,
        ZAIN_FONT_NAME,
        MANROPE_FONT_NAME,
        font_size,
    )

    total_width = sum(run.width for run in runs)
    cursor = center_x - total_width / 2
    for run in runs:
        canvas_page.setFont(run.font_name, font_size)
        canvas_page.drawString(cursor, baseline, run.text)
        cursor += run.width


def _draw_price(
    canvas_page: canvas.Canvas,
    value: str,
    specification: tuple[int, int, int, int] | dict,
    scale: float,
    page_height: float,
) -> None:
    if isinstance(specification, dict):
        box = specification["box"]
        style = {**DEFAULT_FIELD_STYLE, **specification}
    else:
        box = specification
        style = DEFAULT_FIELD_STYLE
    x, y, width, height = _cover(canvas_page, box, style, scale, page_height)
    font_size = style["font_size"] * scale
    canvas_page.setFillColor(HexColor(style["color"]))
    baseline = y + (height - font_size) / 2 + font_size * 0.18
    _draw_mixed_centered_string(
        canvas_page,
        value,
        x + width / 2,
        baseline,
        font_size,
    )


def _draw_change(
    canvas_page: canvas.Canvas,
    row: ProcessedRow,
    specification: tuple[int, int, int, int] | dict,
    scale: float,
    page_height: float,
) -> None:
    if isinstance(specification, dict):
        box = specification["box"]
        style = specification
    else:
        box = specification
        style = DEFAULT_FIELD_STYLE

    x, y, width, height = _cover(canvas_page, box, style, scale, page_height)
    font_size = style["font_size"] * scale
    arrow_size = style["arrow_size"] * scale
    change_text = _display_change(row)
    color = HexColor("#19864A" if row.direction == "+" else "#BA1717")
    if isinstance(specification, dict) and "color" in style:
        color = HexColor(style["color"])
    if row.direction == "0":
        color = HexColor("#666666")
    canvas_page.setFillColor(color)
    canvas_page.setFont(MANROPE_FONT_NAME, font_size)

    text_width = pdfmetrics.stringWidth(change_text, MANROPE_FONT_NAME, font_size)
    if row.direction == "0":
        baseline = y + (height - font_size) / 2 + font_size * 0.18
        canvas_page.drawCentredString(x + width / 2, baseline, change_text)
        return
    gap = 7 * scale
    total_width = arrow_size + gap + text_width
    start_x = x + (width - total_width) / 2
    center_y = y + height / 2
    half_arrow = arrow_size / 2
    path = canvas_page.beginPath()
    if row.direction == "+":
        path.moveTo(start_x, center_y - half_arrow * 0.6)
        path.lineTo(start_x + arrow_size, center_y - half_arrow * 0.6)
        path.lineTo(start_x + half_arrow, center_y + half_arrow * 0.8)
    else:
        path.moveTo(start_x, center_y + half_arrow * 0.6)
        path.lineTo(start_x + arrow_size, center_y + half_arrow * 0.6)
        path.lineTo(start_x + half_arrow, center_y - half_arrow * 0.8)
    path.close()
    canvas_page.drawPath(path, fill=1, stroke=0)

    baseline = y + (height - font_size) / 2 + font_size * 0.18
    canvas_page.drawString(start_x + arrow_size + gap, baseline, change_text)


def _display_change(row: ProcessedRow) -> str:
    if row.direction == "0":
        return f"%{row.change[:-1]}"
    sign = row.change[0]
    amount = row.change[1:-1]
    return f"%{amount}{sign}"


def generate_pdf(
    report_key: str,
    rows: dict[str, ProcessedRow],
    destination: Path,
    report_date: date | None = None,
) -> None:
    if report_key not in REPORTS:
        raise ValueError(f"Unknown report: {report_key}")
    definition = REPORTS[report_key]
    template = TEMPLATE_DIR / definition["template"]
    if not template.is_file():
        raise FileNotFoundError(f"Template image not found: {template}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    report_date = report_date or date.today()
    with tempfile.TemporaryDirectory(prefix=".dated-template-", dir=destination.parent) as temp_dir:
        dated_template = render_dated_template(
            template,
            Path(temp_dir) / "report.jpg",
            report_date,
        )
        page_width, page_height, scale = _page_dimensions(dated_template)
        pdf = canvas.Canvas(str(destination), pagesize=(page_width, page_height))
        _draw_report_page(pdf, report_key, rows, dated_template, scale, page_height)
        pdf.showPage()
        pdf.save()


def _page_dimensions(template: Path) -> tuple[float, float, float]:
    _register_font()
    with Image.open(template) as image:
        image.verify()
    with Image.open(template) as image:
        image_width, image_height = image.size
    page_width = PDF_WIDTH_INCHES * inch
    scale = page_width / image_width
    page_height = image_height * scale
    return page_width, page_height, scale


def _draw_report_page(
    pdf: canvas.Canvas,
    report_key: str,
    rows: dict[str, ProcessedRow],
    template: Path,
    scale: float,
    page_height: float,
) -> None:
    definition = REPORTS[report_key]
    pdf.drawImage(ImageReader(str(template)), 0, 0, width=PDF_WIDTH_INCHES * inch, height=page_height)

    for label, field_config in definition["rows"].items():
        row = rows[label]
        if field_config["price"] is not None:
            if row.price is None:
                raise ValueError(f"Missing price for {report_key}/{label}")
            _draw_price(pdf, row.price, field_config["price"], scale, page_height)
        _draw_change(pdf, row, field_config["change"], scale, page_height)


def _news_lines(
    text: str,
    max_width: float,
    first_line_width: float,
    font_size: float,
) -> list[str]:
    lines: list[str] = []
    current: list[str] = []
    for word in text.split():
        candidate = " ".join((*current, word))
        line_width = max_width if lines else first_line_width
        if current and _mixed_line_width(candidate, font_size) > line_width:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


def _mixed_line_width(text: str, font_size: float) -> float:
    return sum(
        run.width
        for run in visual_text_runs(
            text,
            ZAIN_FONT_NAME,
            MANROPE_FONT_NAME,
            font_size,
        )
    )


def _draw_mixed_news_line(
    pdf: canvas.Canvas,
    text: str,
    right_edge: float,
    baseline: float,
    font_size: float,
    shadow_offset: float,
) -> None:
    runs = visual_text_runs(
        text,
        ZAIN_FONT_NAME,
        MANROPE_FONT_NAME,
        font_size,
    )
    total_width = sum(run.width for run in runs)
    cursor = right_edge - total_width
    for run in runs:
        pdf.setFillColor(HexColor("#555555"))
        pdf.setFont(run.font_name, font_size)
        pdf.drawString(cursor + shadow_offset, baseline - shadow_offset, run.text)
        pdf.setFillColor(HexColor("#111111"))
        pdf.drawString(cursor, baseline, run.text)
        cursor += run.width


def _draw_news_page(
    pdf: canvas.Canvas,
    headlines: list[tuple[str, str]],
    article_images: dict[int, bytes],
    template: Path,
    scale: float,
    page_height: float,
) -> None:
    if len(headlines) < NEWS_COUNT:
        raise ValueError(f"News page requires {NEWS_COUNT} headlines; found {len(headlines)}")

    page_width = PDF_WIDTH_INCHES * inch
    pdf.drawImage(ImageReader(str(template)), 0, 0, width=page_width, height=page_height)
    for index, image_data in article_images.items():
        _draw_news_image(pdf, image_data, NEWS_IMAGE_BOXES[index], scale, page_height)

    for (_, headline), specification in zip(headlines[:NEWS_COUNT], NEWS_HEADLINE_BOXES):
        x, top, width, height = specification["box"]
        pdf.setFillColor(HexColor("#FDFDFD"))
        pdf.rect(
            x * scale,
            page_height - (top + height) * scale,
            width * scale,
            height * scale,
            fill=1,
            stroke=0,
        )

        font_size = specification["font_size"] * scale
        line_height = specification["line_height"] * scale
        max_width = specification.get("text_width", width) * scale
        first_line_width = max_width
        lines = _news_lines(headline, max_width, first_line_width, font_size)
        while len(lines) * line_height > height * scale and font_size > 12 * scale:
            font_size -= scale
            lines = _news_lines(headline, max_width, first_line_width, font_size)
        if len(lines) * line_height > height * scale:
            raise ValueError(f"News headline does not fit its template box: {headline}")

        right_edge = (x + width) * scale
        first_baseline = page_height - top * scale - font_size * 1.15
        for line_index, line in enumerate(lines):
            baseline = first_baseline - line_index * line_height
            line_right_edge = right_edge
            _draw_mixed_news_line(
                pdf,
                line,
                line_right_edge,
                baseline,
                font_size,
                scale,
            )


def _draw_news_image(
    pdf: canvas.Canvas,
    image_data: bytes,
    box: tuple[int, int, int, int],
    scale: float,
    page_height: float,
) -> None:
    x, y, width, height = _point_box(box, scale, page_height)
    pixel_size = (box[2], box[3])
    width_px, height_px = pixel_size
    with Image.open(BytesIO(image_data)) as source:
        image = ImageOps.fit(source.convert("RGB"), pixel_size)

    mask = Image.new("L", pixel_size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, width_px - 1, height_px - 1),
        radius=20,
        fill=255,
    )
    image.putalpha(mask)
    pdf.drawImage(
        ImageReader(image),
        x,
        y,
        width=width,
        height=height,
        mask="auto",
    )


def _resolve_news_articles(
    headlines: list[tuple[str, str]],
) -> tuple[list[tuple[str, str]], dict[int, bytes]]:
    resolved_headlines = list(headlines)
    article_images: dict[int, bytes] = {}
    article_cache: dict[str, NewsArticle] = {}
    for index, (number, headline) in enumerate(headlines[:NEWS_COUNT]):
        parsed = urlsplit(headline.strip())
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            continue
        article_url = headline.strip()
        if article_url not in article_cache:
            article_cache[article_url] = fetch_article(article_url)
        article = article_cache[article_url]
        resolved_headlines[index] = (number, article.title)
        article_images[index] = article.image
    return resolved_headlines, article_images


def generate_combined_pdf(
    report_rows: dict[str, dict[str, ProcessedRow]],
    destination: Path,
    news_headlines: list[str],
    report_date: date | None = None,
) -> Path:
    if len(news_headlines) < NEWS_COUNT:
        raise ValueError(f"News page requires {NEWS_COUNT} headlines; found {len(news_headlines)}")

    news_headlines, article_images = _resolve_news_articles(news_headlines)
    destination.parent.mkdir(parents=True, exist_ok=True)
    report_date = report_date or date.today()
    report_keys = ["currency", "gold", "building_materials", "stock_market"]
    pages = [("Cover", COVER_TEMPLATE, None, True)]
    pages.extend(
        (
            report_key.title(),
            TEMPLATE_DIR / REPORTS[report_key]["template"],
            report_key,
            False,
        )
        for report_key in report_keys
    )
    pages.append(("News", NEWS_TEMPLATE, "news", False))
    image_directory = image_output_directory(destination)

    with tempfile.TemporaryDirectory(prefix=".price-report-", dir=destination.parent) as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        staged_pdf = temp_dir / destination.name
        dated_pages = []
        for page_name, template, report_key, is_cover in pages:
            dated_template = render_dated_template(
                template,
                temp_dir / f"{page_name}.jpg",
                report_date,
                cover=is_cover,
            )
            dated_pages.append((page_name, dated_template, report_key))

        page_width, page_height, scale = _page_dimensions(dated_pages[0][1])
        pdf = canvas.Canvas(str(staged_pdf), pagesize=(page_width, page_height))
        for index, (page_name, template, report_key) in enumerate(dated_pages):
            if index:
                page_width, page_height, scale = _page_dimensions(template)
                pdf.setPageSize((page_width, page_height))
            if report_key is None:
                pdf.drawImage(
                    ImageReader(str(template)),
                    0,
                    0,
                    width=page_width,
                    height=page_height,
                )
            elif report_key == "news":
                _draw_news_page(
                    pdf,
                    news_headlines,
                    article_images,
                    template,
                    scale,
                    page_height,
                )
            else:
                _draw_report_page(
                    pdf,
                    report_key,
                    report_rows[report_key],
                    template,
                    scale,
                    page_height,
                )
            if index != len(dated_pages) - 1:
                pdf.showPage()
        pdf.showPage()
        pdf.save()

        staged_images = temp_dir / "images"
        staged_images.mkdir()
        with pymupdf.open(staged_pdf) as document:
            if document.page_count != len(pages):
                raise RuntimeError(
                    f"Expected {len(pages)} PDF pages, got {document.page_count}"
                )
            for index, (page_name, _, _) in enumerate(dated_pages):
                page = document.load_page(index)
                scale = 1080 / page.rect.width
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                pixmap.save(staged_images / f"{page_name}.jpg")

        image_directory.mkdir(parents=True, exist_ok=True)
        os.replace(staged_pdf, destination)
        for page_name, _, _ in dated_pages:
            os.replace(staged_images / f"{page_name}.jpg", image_directory / f"{page_name}.jpg")

    return destination


def image_output_directory(destination: Path) -> Path:
    return destination.with_name(f"{destination.stem}_images")

