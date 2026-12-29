import os
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from pdf_generator import image_output_directory
from web_app import app


class WebAppTests(TestCase):
    def setUp(self) -> None:
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_upload_returns_pdf_and_page_images_in_zip(self) -> None:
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

        with patch("web_app.generate_report_from_word", side_effect=create_report):
            response = self.client.post(
                "/generate",
                data={
                    "word_file": (
                        BytesIO(b"Word document"),
                        "report.docx",
                    )
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/zip")
        with ZipFile(BytesIO(response.data)) as archive:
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

    def test_upload_rejects_non_docx_files(self) -> None:
        response = self.client.post(
            "/generate",
            data={"word_file": (BytesIO(b"text"), "report.txt")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Upload a .docx", response.data)

    def test_deployed_password_protects_upload_page(self) -> None:
        with patch.dict(
            os.environ,
            {"REQUIRE_PASSWORD": "true", "APP_PASSWORD": "test-password"},
        ):
            response = self.client.get("/")
            authorized_response = self.client.get(
                "/",
                headers={"Authorization": "Basic dXNlcjp0ZXN0LXBhc3N3b3Jk"},
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(authorized_response.status_code, 200)
