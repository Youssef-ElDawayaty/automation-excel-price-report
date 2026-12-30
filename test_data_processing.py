from datetime import date
from io import BytesIO
import unittest
import tempfile
from pathlib import Path
import unicodedata

import pymupdf
import uharfbuzz
from docx import Document
from PIL import Image, ImageChops
from reportlab.pdfgen import canvas

from arabic_shaping import visual_text_runs
from config import (
    COVER_DATE_BOX,
    COVER_TEMPLATE,
    MANROPE_BOLD_FONT,
    NEWS_TEMPLATE,
    REPORT_DATE_BOX,
    REPORTS,
    TEMPLATE_DIR,
    ZAIN_BOLD_FONT,
)
from data_processing import process_tables
from date_rendering import format_arabic_date, render_dated_template
from pdf_generator import (
    MANROPE_FONT_NAME,
    ZAIN_FONT_NAME,
    _draw_mixed_news_line,
    _register_font,
    generate_combined_pdf,
    image_output_directory,
)
from news_articles import NewsArticle
from word_reader import read_word_news, read_word_tables


def _table(header: str, value_header: str, rows: list[list[str]]) -> list[list[str]]:
    return [[header, value_header, "نسبة التغير"], *rows]


def _complete_tables() -> list[list[list[str]]]:
    return [
        _table(
            "العملة",
            "السعر اليوم",
            [
                ["الدولار الأمريكي", "53.91", "▲ +0.07%"],
                ["اليورو", "57.69", "▲ +0.37%"],
                ["الجنيه الإسترليني", "68.88", "▲ +0.22%"],
                ["الريال السعودي", "14.33", "▼ -0.21%"],
                ["الدرهم الإماراتي", "14.68", "▲ +0.14%"],
                ["الدينار الكويتي", "174.48", "▲ +0.45%"],
            ],
        ),
        _table(
            "الصنف",
            "السعر اليوم",
            [
                ["عيار 24", "6,459 جنيه", "▼ -1.54%"],
                ["عيار 21", "5,652 جنيه", "▼ -1.53%"],
                ["عيار 18", "4,844 جنيه", "▼ -1.54%"],
                ["الأونصة العالمية", "3,658 دولار", "▼ -0.54%"],
            ],
        ),
        _table(
            "السلعة",
            "السعر اليوم",
            [
                ["حديد عز", "41,729 جنيه للطن", "▲ +0.21%"],
                ["الأسمنت الرمادي", "4,052 جنيه للطن", "▼ -0.95%"],
                ["اليوريا", "24,434 جنيه للطن", "▼ -0.03%"],
            ],
        ),
        _table(
            "المؤشر",
            "النقاط",
            [
                ["أداء لحظي", "—", "▲ + 0.39%"],
                ["EGX30", "50,609", "▲ + 0.39%"],
                ["EGX70 EWI", "16,502", "▲ + 1.23%"],
                ["EGX100 EWI", "22,094", "▲ + 0.94%"],
            ],
        ),
    ]


class ProcessTablesTests(unittest.TestCase):
    def test_tables_are_matched_by_header_and_rows_not_order(self) -> None:
        reports = process_tables(list(reversed(_complete_tables())))
        self.assertEqual(reports["currency"]["الدولار الأمريكي"].price, "53.91")
        self.assertEqual(reports["gold"]["عيار 24"].price, "6,459")
        self.assertEqual(reports["building_materials"]["حديد عز"].change, "+0.21%")
        session_label = next(
            label
            for label in ("أداء الجلسة", "أداء لحظي")
            if label in reports["stock_market"]
        )
        stock_session = reports["stock_market"][session_label]
        self.assertIsNone(stock_session.price)

    def test_neutral_change_is_supported(self) -> None:
        tables = _complete_tables()
        tables[1][1][2] = "— 0.00%"
        reports = process_tables(tables)
        self.assertEqual(reports["gold"]["عيار 24"].change, "0.00%")
        self.assertEqual(reports["gold"]["عيار 24"].direction, "0")

    def test_missing_expected_row_is_rejected(self) -> None:
        tables = _complete_tables()
        tables[0] = tables[0][:-1]
        with self.assertRaisesRegex(ValueError, "Rows do not match currency"):
            process_tables(tables)

    def test_percentage_direction_must_match_sign(self) -> None:
        tables = _complete_tables()
        tables[0][1][2] = "▼ +0.07%"
        with self.assertRaisesRegex(ValueError, "Missing ▲ direction marker"):
            process_tables(tables)

    def test_arabic_dates_match_cover_and_report_styles(self) -> None:
        report_date = date(2026, 12, 28)
        self.assertEqual(format_arabic_date(report_date), "الاثنين، 28 ديسمبر 2026")
        self.assertEqual(format_arabic_date(report_date, cover=True), "الاثنين 28 ديسمبر 2026")

    def test_harfbuzz_uses_zain_for_arabic_joining_forms(self) -> None:
        _register_font()
        isolated = visual_text_runs("ب", ZAIN_FONT_NAME, MANROPE_FONT_NAME, 24)
        initial_and_final = visual_text_runs("بب", ZAIN_FONT_NAME, MANROPE_FONT_NAME, 24)
        medial = visual_text_runs("ببب", ZAIN_FONT_NAME, MANROPE_FONT_NAME, 24)

        self.assertEqual([run.font_name for run in isolated], [ZAIN_FONT_NAME])
        self.assertEqual(str(isolated[0].text), "ب")
        self.assertEqual([run.font_name for run in initial_and_final], [ZAIN_FONT_NAME])
        self.assertEqual(set(str(initial_and_final[0].text)), {"ﺑ", "ﺐ"})
        self.assertEqual([run.font_name for run in medial], [ZAIN_FONT_NAME])
        self.assertEqual(set(str(medial[0].text)), {"ﺑ", "ﺐ", "ﺒ"})

    def test_mixed_arabic_english_and_numbers_keep_bidi_and_font_runs(self) -> None:
        original = "نمو بنسبة 12.5% في exports"
        runs = visual_text_runs(original, ZAIN_FONT_NAME, MANROPE_FONT_NAME, 24)
        visual_text = "".join(str(run.text) for run in runs)

        self.assertIn("exports", visual_text)
        self.assertIn("%12.5", visual_text)
        self.assertLess(visual_text.index("exports"), visual_text.index("%12.5"))
        self.assertTrue(any(run.font_name == ZAIN_FONT_NAME for run in runs))
        self.assertTrue(any(run.font_name == MANROPE_FONT_NAME for run in runs))
        for run in runs:
            if any(unicodedata.name(character, "").startswith("ARABIC") for character in run.text):
                self.assertEqual(run.font_name, ZAIN_FONT_NAME)
        self.assertEqual(original, "نمو بنسبة 12.5% في exports")

    def test_news_pdf_embeds_zain_and_manrope_fonts(self) -> None:
        _register_font()
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=(600, 160))
        _draw_mixed_news_line(
            pdf,
            "الإحصاء: ارتفاع 12.5% في exports",
            right_edge=580,
            baseline=70,
            font_size=26,
            shadow_offset=1,
        )
        pdf.save()

        with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as document:
            fonts = [font[3].lower() for font in document[0].get_fonts(full=True)]
            self.assertTrue(any("zain" in font for font in fonts), fonts)
            self.assertTrue(any("manrope" in font for font in fonts), fonts)
            self.assertFalse(any("arial" in font for font in fonts), fonts)
            pixmap = document[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
            self.assertTrue(any(channel < 245 for channel in pixmap.samples))

    def test_harfbuzz_shapes_news_and_date_without_missing_zain_glyphs(self) -> None:
        face = uharfbuzz.Face(ZAIN_BOLD_FONT.read_bytes())
        font = uharfbuzz.Font(face)
        for text in (
            "الإحصاء: ارتفاع معدل الفقر في مصر إلى 36.6% خلال 2023/2024",
            format_arabic_date(date(2026, 12, 28)),
            "بِسْمِ الله",
        ):
            buffer = uharfbuzz.Buffer()
            buffer.add_str(text)
            buffer.guess_segment_properties()
            uharfbuzz.shape(font, buffer)
            self.assertTrue(buffer.glyph_infos)
            self.assertTrue(all(info.codepoint != 0 for info in buffer.glyph_infos), text)

    def test_dated_template_renders_shaped_text_in_existing_box(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            output = Path(temporary_dir) / "dated.jpg"
            render_dated_template(
                COVER_TEMPLATE,
                output,
                date(2026, 12, 28),
                cover=True,
            )
            with Image.open(COVER_TEMPLATE) as template, Image.open(output) as dated:
                self.assertEqual(template.size, dated.size)
                self.assertIsNotNone(
                    ImageChops.difference(
                        template.crop(
                            (
                                COVER_DATE_BOX[0],
                                COVER_DATE_BOX[1],
                                COVER_DATE_BOX[0] + COVER_DATE_BOX[2],
                                COVER_DATE_BOX[1] + COVER_DATE_BOX[3],
                            )
                        ),
                        dated.crop(
                            (
                                COVER_DATE_BOX[0],
                                COVER_DATE_BOX[1],
                                COVER_DATE_BOX[0] + COVER_DATE_BOX[2],
                                COVER_DATE_BOX[1] + COVER_DATE_BOX[3],
                            )
                        ),
                    ).getbbox()
                )

    def test_combined_export_has_six_pages_and_six_updated_jpgs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            word_path = Path(temporary_dir) / "four_tables.docx"
            document = Document()
            for rows in _complete_tables():
                table = document.add_table(rows=0, cols=len(rows[0]))
                for values in rows:
                    cells = table.add_row().cells
                    for cell, value in zip(cells, values):
                        cell.text = value
            document.add_paragraph("1- خبر أول")
            document.add_paragraph("2- خبر ثان")
            document.add_paragraph("3- خبر ثالث")
            document.save(word_path)

            tables = read_word_tables(word_path)
            self.assertEqual(len(tables), 4)
            reports = process_tables(tables)
            destination = Path(temporary_dir) / "Combined.pdf"
            report_date = date(2026, 12, 28)
            news = read_word_news(word_path)
            self.assertEqual(news, [("1-", "خبر أول"), ("2-", "خبر ثان"), ("3-", "خبر ثالث")])
            generate_combined_pdf(reports, destination, news, report_date=report_date)

            import pymupdf

            with pymupdf.open(destination) as pdf:
                self.assertEqual(pdf.page_count, 6)

            images_directory = image_output_directory(destination)
            exported_images = sorted(images_directory.glob("*.jpg"))
            self.assertEqual(len(exported_images), 6)
            for image_path in exported_images:
                with Image.open(image_path) as image:
                    self.assertEqual(image.size, (1080, 1350))

            dated_pages = [
                ("Cover.jpg", COVER_TEMPLATE, (70, 71, 350, 50)),
                ("News.jpg", NEWS_TEMPLATE, REPORT_DATE_BOX),
                *(
                    (
                        f"{report_key.title()}.jpg",
                        TEMPLATE_DIR / definition["template"],
                        REPORT_DATE_BOX,
                    )
                    for report_key, definition in REPORTS.items()
                ),
            ]
            for image_name, original_path, (x, y, width, height) in dated_pages:
                with Image.open(original_path) as original:
                    original_date_area = original.crop((x, y, x + width, y + height)).convert("RGB")
                with Image.open(images_directory / image_name) as exported:
                    exported_date_area = exported.crop((x, y, x + width, y + height)).convert("RGB")
                self.assertIsNotNone(
                    ImageChops.difference(original_date_area, exported_date_area).getbbox(),
                    f"Date was not updated in {image_name}",
                )

    def test_news_links_use_article_title_and_image_in_matching_slot(self) -> None:
        from unittest.mock import patch

        image_buffer = BytesIO()
        Image.new("RGB", (120, 70), "#D71920").save(image_buffer, format="PNG")
        image_data = image_buffer.getvalue()
        article_url = "https://www.arabfinance.com/ar/news/newdetails/example"

        with tempfile.TemporaryDirectory() as temporary_dir:
            destination = Path(temporary_dir) / "Combined.pdf"
            headlines = [
                ("1-", "خبر أول"),
                ("2-", "خبر ثان"),
                ("3-", article_url),
            ]
            with patch(
                "pdf_generator.fetch_article",
                return_value=NewsArticle(
                    "فيتش: إيرادات السياحة المصرية إلى 21.2 مليار دولار بحلول 2030",
                    image_data,
                ),
            ) as fetch_article_mock:
                generate_combined_pdf(
                    process_tables(_complete_tables()),
                    destination,
                    headlines,
                    report_date=date(2026, 12, 28),
                )

            fetch_article_mock.assert_called_once_with(article_url)
            with pymupdf.open(destination) as document:
                news_page = document[5]
                self.assertIn("2030", news_page.get_text())
                self.assertEqual(len(news_page.get_images(full=True)), 2)


if __name__ == "__main__":
    unittest.main()

