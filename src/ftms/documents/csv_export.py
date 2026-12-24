"""The traceability and test matrices as CSV: UTF-8, comma separated (SRS-IF-002)."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

from ftms.services.traceability import COLUMNS, TraceRow


def write_traceability_csv(path: Path, rows: Iterable[TraceRow]) -> None:
    write_table_csv(path, COLUMNS, (row.texts() for row in rows))


def write_table_csv(path: Path, columns: Sequence[str], rows: Iterable[Sequence[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([_safe(text) for text in columns])
        writer.writerows([_safe(text) for text in row] for row in rows)


def _safe(text: str) -> str:
    """Stop a spreadsheet from running typed text as a formula."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text
