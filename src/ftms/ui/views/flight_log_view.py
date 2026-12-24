"""Flight log screen: times, results and entries of one flight (SRS section 3.8)."""

from datetime import UTC, date, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError, ValidationError
from ftms.domain.people import Actor, CrewFunction
from ftms.domain.statuses import PointResult
from ftms.domain.units import Quantity, UnitSystem, format_quantity, unit_label
from ftms.services.audit import format_utc
from ftms.services.flight_log import CardLog, FlightLog
from ftms.services.inputs import FlightLogInput, PointLogInput, build
from ftms.services.programs import Program
from ftms.ui.context import AppContext
from ftms.ui.theme import RESULT_COLOURS, coloured_item, make_primary
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.forms import (
    FormDialog,
    NumberEdit,
    choice,
    configuration_choice,
    crew_choice,
    row_of,
    text_area,
)
from ftms.ui.widgets.records import NOT_SPECIFIED, fields_html, record_table, text_html


class FlightLogView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self.log: FlightLog | None = None
        self.flight = QComboBox()
        self.flight.setMinimumWidth(260)
        self.flight.setPlaceholderText("No flight planned yet")
        self.flight.activated.connect(self._load)
        self.details_button = QPushButton("Flight details…")
        self.details_button.clicked.connect(self._edit_details)
        self.close_button = QPushButton("Close flight…")
        make_primary(self.close_button)
        self.close_button.clicked.connect(self._close)
        top = QHBoxLayout()
        top.addWidget(QLabel("Flight"))
        top.addWidget(self.flight)
        top.addStretch()
        top.addWidget(self.details_button)
        top.addWidget(self.close_button)

        self.summary = QTextBrowser()
        self.summary.setMaximumHeight(180)
        self.cards = record_table(
            ["Card", "Test point", "Result", "On condition (UTC)", "Comments and anomalies"],
            stretch=4,
        )
        self.cards.itemSelectionChanged.connect(self._update_buttons)
        self.cards.doubleClicked.connect(self._record)
        self.result_button = QPushButton("Enter result…")
        self.result_button.clicked.connect(self._record)
        self.warnings = QLabel()
        self.warnings.setObjectName("notice")
        self.warnings.setWordWrap(True)
        self.warnings.setTextFormat(Qt.TextFormat.PlainText)
        self.entries = QTextBrowser()
        self.entries.setMaximumHeight(130)
        self.entry_button = QPushButton("Add entry…")
        self.entry_button.clicked.connect(self._add_entry)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.summary)
        layout.addWidget(self.cards, stretch=1)
        layout.addWidget(self.warnings)
        layout.addWidget(self.result_button, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.entries)
        layout.addWidget(self.entry_button, alignment=Qt.AlignmentFlag.AlignRight)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program, current = self._context.program, self.flight.currentData()
        flights = self._context.flights.find(program.id) if program else []
        self.flight.clear()
        for flight in flights:
            text = f"{flight.number}, {flight.planned_date.isoformat()}, {flight.status}"
            self.flight.addItem(text, flight.id)
        index = self.flight.findData(current) if current is not None else -1
        self.flight.setCurrentIndex(index if index >= 0 else len(flights) - 1)
        self._load()

    def _load(self) -> None:
        flight_id, program = self.flight.currentData(), self._context.program
        self.log = self._context.logs.get(flight_id) if flight_id is not None else None
        cards = self.log.cards if self.log else ()
        self.cards.clearSelection()
        self.cards.setRowCount(len(cards))
        for row, item in enumerate(cards):
            self._show_card(row, item)
        if self.log is None or program is None:
            self.summary.setPlainText("Plan a flight on the Sequence screen first.")
            self.entries.setPlainText("")
            self.warnings.hide()
        else:
            units = program.details.unit_system
            self.summary.setHtml(fields_html(_detail_rows(self.log, units)))
            lines = [
                f"{format_utc(entry.timestamp)}  {entry.text} ({entry.author}"
                f"{', note added after closing' if entry.after_closing else ''})"
                for entry in self.log.entries
            ]
            self.entries.setHtml(text_html("\n".join(lines) or "No log entries yet."))
            self.warnings.setText("\n".join(self.log.warnings))
            self.warnings.setVisible(bool(self.log.warnings))
        self._update_buttons()

    def _show_card(self, row: int, item: CardLog) -> None:
        point, log = item.card.point, item.log
        self.cards.setItem(row, 0, QTableWidgetItem(item.card.number))
        self.cards.setItem(row, 1, QTableWidgetItem(f"{point.number}: {point.content.title}"))
        if log is None:
            for column, text in ((2, "Not logged"), (3, ""), (4, "")):
                self.cards.setItem(row, column, QTableWidgetItem(text))
            return
        self.cards.setItem(row, 2, coloured_item(log.result, RESULT_COLOURS[log.result]))
        times = [log.on_condition_start_utc, log.on_condition_end_utc]
        shown = " to ".join(time.strftime("%H:%M") if time else "?" for time in times)
        self.cards.setItem(row, 3, QTableWidgetItem(shown if any(times) else ""))
        parts = [
            ("Pilot", log.pilot_comments),
            ("FTE", log.fte_comments),
            ("Anomaly", log.anomalies),
        ]
        text = "  ".join(f"{name}: {value}" for name, value in parts if value)
        cell = QTableWidgetItem(text.replace("\n", " "))
        cell.setToolTip(text)
        self.cards.setItem(row, 4, cell)

    def selected(self) -> CardLog | None:
        rows = self.cards.selectionModel().selectedRows()
        if self.log is None or not rows or rows[0].row() >= len(self.log.cards):
            return None
        return self.log.cards[rows[0].row()]

    def _is_open(self) -> bool:
        program = self._context.program
        writable = program is not None and not program.archived
        return writable and self.log is not None and not self.log.flight.closed

    def _update_buttons(self) -> None:
        program, is_open = self._context.program, self._is_open()
        self.details_button.setVisible(is_open)
        self.close_button.setVisible(is_open)
        self.result_button.setVisible(is_open)
        self.result_button.setEnabled(self.selected() is not None)
        writable = program is not None and not program.archived
        self.entry_button.setVisible(writable and self.log is not None)
        closed = self.log is not None and self.log.flight.closed
        self.entry_button.setText("Add note…" if closed else "Add entry…")

    def _edit_details(self) -> None:
        program = self._context.program
        if self.log and program and (actor := ensure_actor(self._context, self)):
            FlightDetailsDialog(self._context, actor, program, self.log, self).exec()

    def _record(self) -> None:
        item = self.selected()
        if self.log and item and self._is_open() and (actor := ensure_actor(self._context, self)):
            ResultDialog(self._context, actor, self.log, item, self).exec()

    def _add_entry(self) -> None:
        if self.log and (actor := ensure_actor(self._context, self)):
            EntryDialog(self._context, actor, self.log, self).exec()

    def _close(self) -> None:
        if self.log is None or not (actor := ensure_actor(self._context, self)):
            return
        title = f"Close flight {self.log.flight.number}"
        warnings = "".join(f"\n{line}" for line in self.log.warnings)
        question = f"Confirm the log? After this, only notes can be added.{warnings}"
        if QMessageBox.question(self, title, question) != QMessageBox.StandardButton.Yes:
            return
        try:
            self._context.logs.close(self.log.flight.id, actor)
        except FtmsError as error:
            QMessageBox.warning(self, title, str(error))
        self._context.refresh()


class UtcEdit(QLineEdit):
    """A date and time in UTC. Only a time is enough: the date of the flight is then used."""

    def __init__(self, value: datetime | None, default_date: date) -> None:
        super().__init__(value.astimezone(UTC).strftime("%Y-%m-%d %H:%M") if value else "")
        self._date = default_date
        self.setPlaceholderText(f"{default_date.isoformat()} 09:30, or only 09:30")

    def value(self, name: str) -> datetime | None:
        text = self.text().strip().removesuffix("Z").strip()
        if not text:
            return None
        full = text if " " in text else f"{self._date.isoformat()} {text}"
        try:
            return datetime.strptime(full, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        except ValueError:
            raise ValidationError(f"{name}: enter a UTC time such as 09:30.") from None


class FlightDetailsDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        log: FlightLog,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Details of flight {log.flight.number}", "Save", parent)
        self._context, self._actor, self._log = context, actor, log
        details, units = log.details, program.details.unit_system
        day = _day(log)
        self.takeoff = UtcEdit(details.takeoff_utc, day)
        self.landing = UtcEdit(details.landing_utc, day)
        self.weight = NumberEdit(details.takeoff_weight_kg, Quantity.WEIGHT, units)
        self.fuel = NumberEdit(details.fuel_kg, Quantity.WEIGHT, units)
        self.configuration = configuration_choice(
            context.programs.configurations(program.id), details.configuration_id
        )
        pilots = context.crew.names(CrewFunction.PILOT)
        engineers = context.crew.names(CrewFunction.FTE)
        self.pilot = crew_choice(pilots, details.pilot, "pilots")
        self.copilot = crew_choice(pilots, details.copilot, "pilots", optional=True)
        self.fte = crew_choice(engineers, details.fte, "flight test engineers")
        unit = unit_label(Quantity.WEIGHT, units)
        self.form.addRow("Takeoff (UTC)", self.takeoff)
        self.form.addRow("Landing (UTC)", self.landing)
        self.form.addRow(f"Takeoff weight ({unit})", self.weight)
        self.form.addRow(f"Fuel at takeoff ({unit})", self.fuel)
        self.form.addRow("Configuration", self.configuration)
        self.form.addRow("Pilot", self.pilot)
        self.form.addRow("Co-pilot", self.copilot)
        self.form.addRow("Flight test engineer", self.fte)

    def save(self) -> bool:
        content = build(
            FlightLogInput,
            takeoff_utc=self.takeoff.value("Takeoff"),
            landing_utc=self.landing.value("Landing"),
            takeoff_weight_kg=self.weight.value(),
            fuel_kg=self.fuel.value(),
            configuration_id=self.configuration.currentData(),
            pilot=self.pilot.currentData(),
            copilot=self.copilot.currentData(),
            fte=self.fte.currentData(),
        )
        self._context.logs.save_details(self._log.flight.id, content, self._actor)
        self._context.refresh()
        return True


class ResultDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        log: FlightLog,
        item: CardLog,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Result of {item.card.number}", "Save", parent)
        self._context, self._actor, self._log, self._item = context, actor, log, item
        old, day = item.log, _day(log)
        point = item.card.point
        self.result_box = choice(PointResult, old.result if old else None)
        self.start = UtcEdit(old.on_condition_start_utc if old else None, day)
        self.end = UtcEdit(old.on_condition_end_utc if old else None, day)
        self.pilot = text_area(old.pilot_comments if old else "")
        self.fte = text_area(old.fte_comments if old else "")
        self.anomalies = text_area(old.anomalies if old else "")
        self.form.addRow("Test point", QLabel(f"{point.number}: {point.content.title}"))
        self.form.addRow("Result", self.result_box)
        times = row_of([self.start, QLabel("to"), self.end])
        self.form.addRow("On condition (UTC)", times)
        self.form.addRow("Pilot comments", self.pilot)
        self.form.addRow("FTE comments", self.fte)
        self.form.addRow("Anomalies", self.anomalies)
        self.resize(640, self.sizeHint().height())

    def save(self) -> bool:
        content = build(
            PointLogInput,
            result=self.result_box.currentData(),
            on_condition_start_utc=self.start.value("Start"),
            on_condition_end_utc=self.end.value("End"),
            pilot_comments=self.pilot.toPlainText(),
            fte_comments=self.fte.toPlainText(),
            anomalies=self.anomalies.toPlainText(),
        )
        self._context.logs.record(self._log.flight.id, self._item.card.id, content, self._actor)
        self._context.refresh()
        return True


class EntryDialog(FormDialog):
    def __init__(
        self, context: AppContext, actor: Actor, log: FlightLog, parent: QWidget | None = None
    ) -> None:
        closed = log.flight.closed
        super().__init__("Add note" if closed else "Add log entry", "Add", parent)
        self._context, self._actor, self._log = context, actor, log
        self.time = UtcEdit(datetime.now(UTC) if closed else None, _day(log))
        self.text = text_area()
        self.form.addRow("Time (UTC)", self.time)
        self.form.addRow("Text", self.text)

    def save(self) -> bool:
        moment = self.time.value("Time")
        if moment is None:
            raise ValidationError("Time is required.")
        text = self.text.toPlainText()
        self._context.logs.add_entry(self._log.flight.id, moment, text, self._actor)
        self._context.refresh()
        return True


def _day(log: FlightLog) -> date:
    takeoff = log.details.takeoff_utc
    return takeoff.astimezone(UTC).date() if takeoff else log.flight.planned_date


def _detail_rows(log: FlightLog, units: UnitSystem) -> list[tuple[str, str]]:
    details = log.details

    def weight(value: float | None) -> str:
        return NOT_SPECIFIED if value is None else format_quantity(value, Quantity.WEIGHT, units)

    def moment(value: datetime | None) -> str:
        return format_utc(value) if value else NOT_SPECIFIED

    state = "Open"
    if log.closed_at:
        state = f"Closed {format_utc(log.closed_at)} by {log.closed_by}"
    crew = f"Pilot {details.pilot}, co-pilot {details.copilot or 'none'}, FTE {details.fte}"
    return [
        ("Log", state),
        ("Aircraft", log.flight.aircraft.name),
        ("Crew", crew),
        ("Configuration", log.flight.configuration_name or NOT_SPECIFIED),
        ("Takeoff and landing", f"{moment(details.takeoff_utc)}, {moment(details.landing_utc)}"),
        ("Weight and fuel", f"{weight(details.takeoff_weight_kg)}, {weight(details.fuel_kg)}"),
    ]
