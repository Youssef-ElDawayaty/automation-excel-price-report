import hmac
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from docx.opc.exceptions import PackageNotFoundError
from flask import Flask, Response, render_template, request, send_file

from pdf_generator import image_output_directory
from report_generation import generate_report_from_word

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024


def _check_access() -> Response | tuple[str, int] | None:
    password = os.environ.get("APP_PASSWORD", "")
    password_required = os.environ.get("REQUIRE_PASSWORD", "").lower() == "true"
    if password_required and not password:
        return "Server password is not configured.", 503
    if password:
        credentials = request.authorization
        if credentials is None or not hmac.compare_digest(
            credentials.password or "",
            password,
        ):
            return Response(
                "Authentication required.",
                status=401,
                headers={"WWW-Authenticate": 'Basic realm="Price Report Exporter"'},
            )
    return None


@app.get("/")
def index():
    access_error = _check_access()
    if access_error is not None:
        return access_error
    return render_template("index.html")


@app.post("/generate")
def generate():
    access_error = _check_access()
    if access_error is not None:
        return access_error

    uploaded_file = request.files.get("word_file")
    if uploaded_file is None or not uploaded_file.filename:
        return render_template("index.html", error="Choose a Word document to upload."), 400
    if Path(uploaded_file.filename).suffix.lower() != ".docx":
        return render_template("index.html", error="Upload a .docx Word document."), 400

    try:
        with TemporaryDirectory(prefix="price-report-") as temporary_directory:
            working_directory = Path(temporary_directory)
            source = working_directory / "uploaded.docx"
            destination = working_directory / "Price_Report.pdf"
            uploaded_file.save(source)
            generate_report_from_word(source, destination)

            archive_buffer = BytesIO()
            with ZipFile(archive_buffer, "w", ZIP_DEFLATED) as archive:
                archive.write(destination, destination.name)
                images = image_output_directory(destination)
                for image in sorted(images.glob("*.jpg")):
                    archive.write(image, f"{images.name}/{image.name}")
            archive_buffer.seek(0)

        return send_file(
            archive_buffer,
            mimetype="application/zip",
            as_attachment=True,
            download_name="Price_Report.zip",
        )
    except (BadZipFile, PackageNotFoundError):
        return render_template(
            "index.html",
            error="The uploaded file could not be read as a valid Word document.",
        ), 400
    except (OSError, ValueError) as error:
        return render_template("index.html", error=str(error)), 400


@app.get("/health")
def health():
    if (
        os.environ.get("REQUIRE_PASSWORD", "").lower() == "true"
        and not os.environ.get("APP_PASSWORD")
    ):
        return "Server password is not configured.", 503
    return "OK"


@app.errorhandler(413)
def upload_too_large(_error):
    return render_template("index.html", error="The file is too large. Maximum size is 50 MB."), 413


if __name__ == "__main__":
    print("Open http://127.0.0.1:5000 in your browser.")
    app.run(host="127.0.0.1", port=5000)
