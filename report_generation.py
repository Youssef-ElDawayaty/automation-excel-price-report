from datetime import date
from pathlib import Path

from data_processing import process_tables
from pdf_generator import generate_combined_pdf
from word_reader import read_word_news, read_word_tables


def generate_report_from_word(
    source: Path,
    destination: Path,
    report_date: date | None = None,
) -> Path:
    report_rows = process_tables(read_word_tables(source))
    news_headlines = read_word_news(source)
    if len(news_headlines) < 3:
        raise ValueError(
            f"The Word file needs at least 3 numbered news items; found {len(news_headlines)}"
        )
    return generate_combined_pdf(report_rows, destination, news_headlines, report_date)
