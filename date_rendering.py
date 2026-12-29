from io import BytesIO
from datetime import date
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageStat
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from arabic_shaping import visual_text_runs
from config import (
    COVER_DATE_BOX,
    DATE_COLOR,
    DATE_FONT_SIZE,
    MANROPE_BOLD_FONT,
    REPORT_DATE_BOX,
    ZAIN_BOLD_FONT,
)

DATE_MANROPE_FONT_NAME = "DateManrope"
DATE_ZAIN_FONT_NAME = "DateZain"

WEEKDAYS = (
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
)
MONTHS = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)


def format_arabic_date(value: date, cover: bool = False) -> str:
    separator = " " if cover else "، "
    return f"{WEEKDAYS[value.weekday()]}{separator}{value.day} {MONTHS[value.month - 1]} {value.year}"


def _register_date_fonts() -> None:
    for path, font_name in (
        (MANROPE_BOLD_FONT, DATE_MANROPE_FONT_NAME),
        (ZAIN_BOLD_FONT, DATE_ZAIN_FONT_NAME),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"Date font not found: {path}")
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(path)))


def render_dated_template(
    template: Path,
    destination: Path,
    value: date,
    cover: bool = False,
) -> Path:
    if not template.is_file():
        raise FileNotFoundError(f"Template image not found: {template}")
    _register_date_fonts()

    image = Image.open(template).convert("RGB")
    draw = ImageDraw.Draw(image)
    x, y, width, height = COVER_DATE_BOX if cover else REPORT_DATE_BOX
    background_crop = image.crop((x + width + 8, y, x + width + 108, y + height))
    background = tuple(round(channel) for channel in ImageStat.Stat(background_crop).median)
    draw.rectangle((x, y, x + width, y + height), fill=background)

    logical_text = format_arabic_date(value, cover=cover)
    font_size = DATE_FONT_SIZE
    runs = []
    text_width = 0.0
    text_height = 0.0
    while font_size > 20:
        runs = visual_text_runs(
            logical_text,
            DATE_ZAIN_FONT_NAME,
            DATE_MANROPE_FONT_NAME,
            font_size,
        )
        text_width = sum(run.width for run in runs)
        text_height = max(
            (
                ascent - descent
                for run in runs
                for ascent, descent in [
                    pdfmetrics.getAscentDescent(run.font_name, font_size)
                ]
            ),
            default=0,
        )
        if text_width <= width:
            break
        font_size -= 1

    if text_width > width:
        raise ValueError(f"Date text does not fit its configured header box: {logical_text}")

    text_x = x + (width - text_width) // 2
    text_y = y + (height - text_height) // 2
    pdf_buffer = BytesIO()
    overlay_pdf = canvas.Canvas(
        pdf_buffer,
        pagesize=(image.width, image.height),
    )
    overlay_pdf.setFillColor(DATE_COLOR)
    for run in runs:
        ascent, _ = pdfmetrics.getAscentDescent(run.font_name, font_size)
        overlay_pdf.setFont(run.font_name, font_size)
        overlay_pdf.drawString(
            text_x,
            image.height - text_y - ascent,
            run.text,
        )
        text_x += run.width
    overlay_pdf.save()

    with pymupdf.open(stream=pdf_buffer.getvalue(), filetype="pdf") as document:
        pixmap = document[0].get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=True)
        overlay = Image.frombytes(
            "RGBA",
            (pixmap.width, pixmap.height),
            pixmap.samples,
        )
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format="JPEG", quality=95, subsampling=0)
    return destination
