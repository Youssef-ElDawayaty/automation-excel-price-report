from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

import streamlit as st
from docx.opc.exceptions import PackageNotFoundError

from pdf_generator import image_output_directory
from report_generation import generate_report_from_word

MAX_UPLOAD_SIZE = 50 * 1024 * 1024
PAGE_IMAGE_COUNT = 6


def _download_file_name(name: str) -> str:
    name = name.strip()
    if name.lower().endswith(".zip"):
        name = name[:-4]
    if not name or name in {".", ".."} or any(
        ord(character) < 32 or character in '<>:"/\\|?*' for character in name
    ):
        raise ValueError("Enter a valid ZIP file name without path separators.")
    return f"{name}.zip"


def _build_report_archive(word_document: bytes) -> bytes:
    with TemporaryDirectory(prefix="price-report-") as temporary_directory:
        working_directory = Path(temporary_directory)
        source = working_directory / "uploaded.docx"
        destination = working_directory / "Price_Report.pdf"
        source.write_bytes(word_document)
        generate_report_from_word(source, destination)

        image_directory = image_output_directory(destination)
        images = sorted(image_directory.glob("*.jpg"))
        if len(images) != PAGE_IMAGE_COUNT:
            raise RuntimeError(
                f"Expected {PAGE_IMAGE_COUNT} page images, found {len(images)}"
            )

        archive_buffer = BytesIO()
        with ZipFile(archive_buffer, "w", ZIP_DEFLATED) as archive:
            archive.write(destination, destination.name)
            for image in images:
                archive.write(image, f"{image_directory.name}/{image.name}")
        return archive_buffer.getvalue()


def main() -> None:
    st.set_page_config(page_title="Price Report Exporter", page_icon="📊")
    st.title("Price Report Exporter")
    st.write("Upload a Word document to generate the report PDF and six page images.")
    zip_name = st.text_input("ZIP file name", value="Price_Report")

    uploaded_file = st.file_uploader(
        "Word document (.docx)",
        type=["docx"],
        help="Files up to 50 MB are supported.",
    )
    if uploaded_file is None:
        return

    word_document = uploaded_file.getvalue()
    if len(word_document) > MAX_UPLOAD_SIZE:
        st.error("The file is too large. Maximum size is 50 MB.")
        return

    upload_digest = sha256(word_document).hexdigest()
    if st.session_state.get("archive_upload_digest") != upload_digest:
        st.session_state.pop("report_archive", None)

    if st.button("Generate report"):
        st.session_state.pop("report_archive", None)
        try:
            with st.spinner("Generating the PDF and page images..."):
                st.session_state["report_archive"] = _build_report_archive(word_document)
                st.session_state["archive_upload_digest"] = upload_digest
        except (BadZipFile, PackageNotFoundError):
            st.error("The uploaded file could not be read as a valid Word document.")
            return
        except (OSError, ValueError) as error:
            st.error(str(error))
            return
        except RuntimeError as error:
            st.error(f"Could not complete the report: {error}")
            return
        st.success("Your report is ready.")

    if st.session_state.get("archive_upload_digest") == upload_digest:
        archive = st.session_state.get("report_archive")
        if archive is not None:
            try:
                download_name = _download_file_name(zip_name)
            except ValueError as error:
                st.error(str(error))
            else:
                st.download_button(
                    "Download PDF and six images",
                    data=archive,
                    file_name=download_name,
                    mime="application/zip",
                )


if __name__ == "__main__":
    main()
