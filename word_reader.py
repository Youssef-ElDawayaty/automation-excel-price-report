from pathlib import Path
import re

from docx import Document

NEWS_LINE = re.compile(r"^\s*([0-9٠-٩]+)\s*(?:[-.)]\s*)?(.+?)\s*$")


def read_word_tables(path: Path) -> list[list[list[str]]]:
    if not path.is_file():
        raise FileNotFoundError(f"Word document not found: {path}")

    document = Document(path)
    tables = []
    for table in document.tables:
        rows = []
        for row in table.rows:
            rows.append([cell.text.strip() for cell in row.cells])
        tables.append(rows)
    return tables


def read_word_news(path: Path) -> list[tuple[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Word document not found: {path}")

    document = Document(path)
    headlines = []
    list_counter = 0
    for paragraph in document.paragraphs:
        has_numbering = (
            paragraph._p.pPr is not None
            and paragraph._p.pPr.numPr is not None
        )
        style_name = (paragraph.style.name if paragraph.style else "").lower()
        is_list_paragraph = has_numbering or "list" in style_name
        for line in paragraph.text.splitlines():
            match = NEWS_LINE.match(line)
            if match:
                number_text = match.group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
                headlines.append((f"{number_text}-", match.group(2).strip()))
            elif line.strip() and is_list_paragraph:
                list_counter += 1
                headlines.append((f"{list_counter}-", line.strip()))
    return headlines

