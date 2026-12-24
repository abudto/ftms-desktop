"""Building blocks to show records: a table to select from and details as HTML."""

from collections.abc import Callable, Iterable, Sequence
from html import escape

from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget

from ftms.services.audit import AuditEntry, format_utc
from ftms.services.conditions import NOT_SPECIFIED as NOT_SPECIFIED


def record_table(columns: Sequence[str], stretch: int) -> QTableWidget:
    """A read-only table where one row can be selected. The `stretch` column fills the width."""
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(list(columns))
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.verticalHeader().hide()
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return table


def range_text(low: float | None, high: float | None, show: Callable[[float], str]) -> str:
    if low is not None and high is not None:
        return show(low) if low == high else f"{show(low)} to {show(high)}"
    if low is not None:
        return f"{show(low)} or more"
    if high is not None:
        return f"Up to {show(high)}"
    return NOT_SPECIFIED


def text_html(value: str) -> str:
    """Typed text, never read as HTML."""
    return escape(value).replace("\n", "<br>")


def warnings_html(warnings: Iterable[str]) -> str:
    return "".join(f"<p><b>Warning:</b> {escape(warning)}</p>" for warning in warnings)


def fields_html(rows: Iterable[tuple[str, str]]) -> str:
    cells = (f"<tr><td><b>{name}</b></td><td>{text_html(value)}</td></tr>" for name, value in rows)
    return f"<table cellpadding='3'>{''.join(cells)}</table>"


def history_html(history: Iterable[AuditEntry]) -> str:
    parts = ["<p><b>History</b></p>"]
    for entry in history:
        line = f"{format_utc(entry.timestamp)}  {entry.new_value}"
        line += f", by {entry.user_name} ({entry.user_role})"
        if entry.comment:
            line += f": {entry.comment}"
        parts.append(f"<p>{text_html(line)}</p>")
    return "".join(parts)
