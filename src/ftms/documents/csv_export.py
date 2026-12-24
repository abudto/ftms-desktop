"""The traceability matrix as CSV: UTF-8, comma separated (SRS-IF-002)."""

import csv
from collections.abc import Iterable
from pathlib import Path

from ftms.services.traceability import COLUMNS, TraceRow


def write_traceability_csv(path: Path, rows: Iterable[TraceRow]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows([_safe(text) for text in row.texts()] for row in rows)


def _safe(text: str) -> str:
    """Stop a spreadsheet from running typed text as a formula."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text
