import re
from dataclasses import dataclass

import pandas as pd

from config import REPORTS

CHANGE_PATTERN = re.compile(r"([+-])\s*([\d,]+(?:\.\d+)?)\s*%")
NEUTRAL_CHANGE_PATTERN = re.compile(r"(?:—|0)\s*([\d,]+(?:\.\d+)?)\s*%")
PRICE_PATTERN = re.compile(r"^\s*([\d,]+(?:\.\d+)?)")
UP_ARROW = "▲"
DOWN_ARROW = "▼"
STOCK_MARKET_SESSION_LABELS = {"أداء الجلسة", "أداء لحظي"}


@dataclass(frozen=True)
class ProcessedRow:
    label: str
    price: str | None
    change: str
    direction: str


def _normalize_cell(value: object) -> str:
    return " ".join(str(value).split())


def _parse_change(value: str, label: str) -> tuple[str, str]:
    neutral_match = NEUTRAL_CHANGE_PATTERN.search(value)
    if neutral_match is not None and ("—" in value or "0.00" in value):
        amount = neutral_match.group(1)
        if "▲" in value or "▼" in value:
            raise ValueError(f"Conflicting neutral and directional markers for {label}: {value!r}")
        return f"{amount}%", "0"

    match = CHANGE_PATTERN.search(value)
    if match is None:
        raise ValueError(f"Missing signed percentage for {label}: {value!r}")

    sign, amount = match.groups()
    direction_marker = UP_ARROW if sign == "+" else DOWN_ARROW
    if direction_marker not in value:
        raise ValueError(f"Missing {direction_marker} direction marker for {label}: {value!r}")
    other_marker = DOWN_ARROW if sign == "+" else UP_ARROW
    if other_marker in value:
        raise ValueError(f"Conflicting direction markers for {label}: {value!r}")
    return f"{sign}{amount}%", sign


def _parse_price(value: str, label: str) -> str:
    match = PRICE_PATTERN.match(value)
    if match is None:
        raise ValueError(f"Missing numeric price for {label}: {value!r}")
    return match.group(1)


def process_tables(tables: list[list[list[str]]]) -> dict[str, dict[str, ProcessedRow]]:
    reports_by_header = {definition["header"]: key for key, definition in REPORTS.items()}
    found: dict[str, dict[str, ProcessedRow]] = {}

    for table_number, table in enumerate(tables, start=1):
        if len(table) < 2:
            raise ValueError(f"Word table {table_number} has no data rows")
        headers = [_normalize_cell(value) for value in table[0]]
        if len(headers) < 3 or headers[0] not in reports_by_header:
            raise ValueError(f"Unrecognized Word table {table_number} headers: {headers!r}")

        report_key = reports_by_header[headers[0]]
        if report_key in found:
            raise ValueError(f"Duplicate Word table for report {report_key!r}")
        if "السعر اليوم" not in headers and "النقاط" not in headers:
            raise ValueError(f"Missing value column in Word table {table_number}: {headers!r}")
        if "نسبة التغير" not in headers:
            raise ValueError(f"Missing change column in Word table {table_number}: {headers!r}")

        frame = pd.DataFrame(table[1:], columns=headers)
        value_column = "السعر اليوم" if "السعر اليوم" in frame.columns else "النقاط"
        row_config = REPORTS[report_key]["rows"]
        processed: dict[str, ProcessedRow] = {}

        for _, record in frame.iterrows():
            label = _normalize_cell(record[headers[0]])
            if (
                report_key == "stock_market"
                and label in STOCK_MARKET_SESSION_LABELS
                and label not in row_config
            ):
                label = next(
                    (candidate for candidate in STOCK_MARKET_SESSION_LABELS if candidate in row_config),
                    label,
                )
            if label not in row_config:
                raise ValueError(f"Unexpected row {label!r} in {report_key} table")
            if label in processed:
                raise ValueError(f"Duplicate row {label!r} in {report_key} table")

            raw_value = _normalize_cell(record[value_column])
            raw_change = _normalize_cell(record["نسبة التغير"])
            price = None if row_config[label]["price"] is None else _parse_price(raw_value, label)
            change, direction = _parse_change(raw_change, label)
            processed[label] = ProcessedRow(label, price, change, direction)

        expected = set(row_config)
        actual = set(processed)
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise ValueError(
                f"Rows do not match {report_key} template; missing={missing}, extra={extra}"
            )
        found[report_key] = processed

    expected_reports = set(REPORTS)
    if set(found) != expected_reports:
        missing_reports = sorted(expected_reports - set(found))
        raise ValueError(f"Missing Word tables for reports: {missing_reports}")
    return found

