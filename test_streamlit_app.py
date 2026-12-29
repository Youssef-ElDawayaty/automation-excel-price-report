from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from pdf_generator import image_output_directory
from streamlit_app import _build_report_archive, _download_file_name


class StreamlitReportTests(TestCase):
    def test_download_file_name_adds_zip_extension(self) -> None:
        self.assertEqual(_download_file_name("  Daily Prices  "), "Daily Prices.zip")
        self.assertEqual(_download_file_name("Daily Prices.ZIP"), "Daily Prices.zip")

    def test_download_file_name_rejects_invalid_names(self) -> None:
        for name in ("", "   ", "../report", "report/name"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "valid ZIP file name"):
                    _download_file_name(name)

    def test_generated_archive_contains_pdf_and_six_page_images(self) -> None:
        def create_report(_source: Path, destination: Path) -> Path:
            destination.write_bytes(b"PDF report")
            images = image_output_directory(destination)
            images.mkdir()
            for name in (
                "Cover.jpg",
                "Currency.jpg",
                "Gold.jpg",
                "Building_Materials.jpg",
                "Stock_Market.jpg",
                "News.jpg",
            ):
                (images / name).write_bytes(name.encode())
            return destination

        with patch("streamlit_app.generate_report_from_word", side_effect=create_report):
            report_archive = _build_report_archive(b"Word document")

        with ZipFile(BytesIO(report_archive)) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {
                    "Price_Report.pdf",
                    "Price_Report_images/Cover.jpg",
                    "Price_Report_images/Currency.jpg",
                    "Price_Report_images/Gold.jpg",
                    "Price_Report_images/Building_Materials.jpg",
                    "Price_Report_images/Stock_Market.jpg",
                    "Price_Report_images/News.jpg",
                },
            )

    def test_missing_page_image_is_reported(self) -> None:
        def create_incomplete_report(_source: Path, destination: Path) -> Path:
            destination.write_bytes(b"PDF report")
            images = image_output_directory(destination)
            images.mkdir()
            (images / "Cover.jpg").write_bytes(b"Cover")
            return destination

        with patch(
            "streamlit_app.generate_report_from_word",
            side_effect=create_incomplete_report,
        ):
            with self.assertRaisesRegex(RuntimeError, "Expected 6 page images"):
                _build_report_archive(b"Word document")
