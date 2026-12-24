"""Reports screen: post-flight reports and the traceability matrix (SRS 3.9 and 3.10)."""

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ftms.documents.csv_export import write_traceability_csv
from ftms.documents.layout import PAGE_SIZES
from ftms.documents.post_flight_report import write_post_flight_report
from ftms.domain.statuses import TestPointStatus
from ftms.services.traceability import COLUMNS, TraceRow
from ftms.ui.context import AppContext
from ftms.ui.theme import POINT_COLOURS, coloured_item, make_primary
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.export import save_document
from ftms.ui.widgets.records import record_table


class ReportsView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self.reports = _ReportTab(context)
        self.matrix = _MatrixTab(context)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.reports, "Post-flight report")
        self.tabs.addTab(self.matrix, "Traceability matrix")
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)


class _ReportTab(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._shown: tuple[int | None, str] = (None, "")  # flight, and its saved debrief
        self.flight = QComboBox()
        self.flight.setMinimumWidth(240)
        self.flight.setPlaceholderText("No closed flight yet")
        self.flight.currentIndexChanged.connect(self._load)
        self.page_size = QComboBox()
        self.page_size.addItems(list(PAGE_SIZES))
        self.debrief = QPlainTextEdit()
        self.debrief.setPlaceholderText("What was achieved, what was learned, what comes next.")
        self.save_button = QPushButton("Save debrief")
        self.save_button.clicked.connect(self._save)
        self.export_button = QPushButton("Post-flight report PDF…")
        make_primary(self.export_button)
        self.export_button.clicked.connect(self._export)
        top = QHBoxLayout()
        top.addWidget(QLabel("Closed flight"))
        top.addWidget(self.flight)
        top.addStretch()
        top.addWidget(QLabel("Page size"))
        top.addWidget(self.page_size)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.export_button)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(QLabel("Debrief summary, printed in the report"))
        layout.addWidget(self.debrief, stretch=1)
        layout.addLayout(buttons)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program, current = self._context.program, self.flight.currentData()
        flights = self._context.flights.find(program.id) if program else []
        self.flight.blockSignals(True)
        self.flight.clear()
        for flight in flights:
            if flight.closed:
                text = f"{flight.number}, {flight.planned_date.isoformat()}"
                self.flight.addItem(text, flight.id)
        index = self.flight.findData(current) if current is not None else -1
        self.flight.setCurrentIndex(index if index >= 0 else self.flight.count() - 1)
        self.flight.blockSignals(False)
        self._load()

    def _load(self) -> None:
        flight_id, program = self.flight.currentData(), self._context.program
        saved = self._context.logs.get(flight_id).debrief_summary if flight_id else ""
        # A refresh must not throw away text that is being typed for the same flight.
        shown_flight, shown_text = self._shown
        if flight_id != shown_flight or self.debrief.toPlainText() == shown_text:
            self.debrief.setPlainText(saved)
        self._shown = (flight_id, saved)
        self.debrief.setEnabled(flight_id is not None)
        self.export_button.setEnabled(flight_id is not None)
        writable = program is not None and not program.archived
        self.debrief.setReadOnly(not writable)
        self.save_button.setEnabled(flight_id is not None and writable)

    def _save(self) -> bool:
        flight_id = self.flight.currentData()
        if flight_id is None or not (actor := ensure_actor(self._context, self)):
            return False
        text = self.debrief.toPlainText()
        self._context.logs.set_debrief(flight_id, text, actor)
        self.debrief.setPlainText(text.strip())
        self._shown = (flight_id, text.strip())
        self._context.refresh()
        return True

    def _export(self) -> None:
        flight_id, program = self.flight.currentData(), self._context.program
        if flight_id is None or program is None:
            return
        changed = self.debrief.toPlainText() != self._shown[1]
        if changed and not self._save():
            return
        log = self._context.logs.get(flight_id)
        size = self.page_size.currentText()
        save_document(
            self,
            f"Post-flight report, flight {log.flight.number}",
            f"Flight {log.flight.number} report.pdf",
            "PDF (*.pdf)",
            lambda path: write_post_flight_report(path, program, log, size),
        )


class _MatrixTab(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self.rows: list[TraceRow] = []
        self.requirement, self.status, self.flight = QComboBox(), QComboBox(), QComboBox()
        self.status.addItem("All statuses", None)
        for status in TestPointStatus:
            self.status.addItem(status.value, status)
        self.export_button = QPushButton("Export CSV…")
        make_primary(self.export_button)
        self.export_button.clicked.connect(self._export)
        top = QHBoxLayout()
        for box in (self.requirement, self.status, self.flight):
            box.currentIndexChanged.connect(self._show_rows)
            top.addWidget(box)
        top.addStretch()
        top.addWidget(self.export_button)
        self.table = record_table(COLUMNS, stretch=2)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, stretch=1)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        requirements = self._context.requirements.find(program.id) if program else []
        flights = self._context.flights.find(program.id) if program else []
        _fill(self.requirement, "All requirements", [item.number for item in requirements])
        _fill(self.flight, "All flights", [item.number for item in flights])
        self._show_rows()

    def _show_rows(self) -> None:
        program = self._context.program
        self.rows = (
            self._context.traceability.rows(
                program.id,
                self.requirement.currentData(),
                self.status.currentData(),
                self.flight.currentData(),
            )
            if program
            else []
        )
        self.table.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            texts = item.texts()
            for column, text in enumerate(texts[:-1]):
                self.table.setItem(row, column, QTableWidgetItem(text))
            status = coloured_item(item.status, POINT_COLOURS[item.status])
            self.table.setItem(row, len(texts) - 1, status)
        self.export_button.setEnabled(bool(self.rows))

    def _export(self) -> None:
        save_document(
            self,
            "Export traceability matrix",
            "Traceability matrix.csv",
            "CSV (*.csv)",
            lambda path: write_traceability_csv(path, self.rows),
        )


def _fill(box: QComboBox, everything: str, values: list[str]) -> None:
    current = box.currentData()
    box.blockSignals(True)
    box.clear()
    box.addItem(everything, None)
    for value in values:
        box.addItem(value, value)
    box.setCurrentIndex(max(box.findData(current), 0) if current is not None else 0)
    box.blockSignals(False)
