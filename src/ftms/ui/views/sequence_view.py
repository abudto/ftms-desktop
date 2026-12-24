"""Sequence screen: flights and their ordered test cards (SRS section 3.7)."""

from collections.abc import Callable

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ftms.documents.sequence_pdf import write_sequence_pdf
from ftms.domain.errors import FtmsError, ValidationError
from ftms.domain.people import Actor, CrewFunction
from ftms.domain.statuses import TestPointStatus
from ftms.services.inputs import FlightInput, build
from ftms.services.programs import Program
from ftms.services.sequencing import Flight, SequenceItem
from ftms.services.test_cards import Card
from ftms.ui.context import AppContext
from ftms.ui.theme import (
    APPROVED_COLOURS,
    FLIGHT_COLOURS,
    NOT_APPROVED_COLOURS,
    RISK_COLOURS,
    coloured_item,
    make_primary,
)
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.export import save_document
from ftms.ui.widgets.forms import FormDialog, configuration_choice, crew_choice
from ftms.ui.widgets.records import record_table


class SequenceView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._flights: list[Flight] = []
        self.notice = QLabel()
        self.notice.setObjectName("notice")
        self.new_button = QPushButton("New flight…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(self.notice)
        top.addStretch()
        top.addWidget(self.new_button)

        self.table = record_table(["Flight", "Date", "Cards", "Status"], stretch=1)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.edit_button = QPushButton("Edit flight…")
        self.edit_button.clicked.connect(self._edit)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.table)
        left_layout.addWidget(self.edit_button, alignment=Qt.AlignmentFlag.AlignRight)

        self.heading = QLabel()
        self.heading.setObjectName("section")
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.cards = record_table(["#", "Card", "Test point", "Risk", "State"], stretch=2)
        self.cards.itemSelectionChanged.connect(self._update_buttons)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setTextFormat(Qt.TextFormat.PlainText)
        self.acknowledge_button = QPushButton("Acknowledge build-up warning")
        self.acknowledge_button.clicked.connect(self._acknowledge)
        self.add_button = QPushButton("Add cards…")
        self.add_button.clicked.connect(self._add_cards)
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(self._remove)
        self.up_button = QPushButton("Move up")
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button = QPushButton("Move down")
        self.down_button.clicked.connect(lambda: self._move(1))
        self.pdf_button = QPushButton("Sequence PDF…")
        self.pdf_button.clicked.connect(self._export)
        buttons = QHBoxLayout()
        buttons.addStretch()
        for button in (
            self.up_button,
            self.down_button,
            self.remove_button,
            self.add_button,
            self.pdf_button,
        ):
            buttons.addWidget(button)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.heading)
        right_layout.addWidget(self.cards, stretch=1)
        right_layout.addWidget(self.warnings)
        right_layout.addWidget(self.acknowledge_button, alignment=Qt.AlignmentFlag.AlignLeft)
        right_layout.addLayout(buttons)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([340, 660])
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter, stretch=1)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program, selected = self._context.program, self.selected()
        self._flights = self._context.flights.find(program.id) if program else []
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._flights))
        for row, flight in enumerate(self._flights):
            texts = [flight.number, flight.planned_date.isoformat(), str(len(flight.items))]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
            status = coloured_item(flight.status, FLIGHT_COLOURS[flight.status])
            self.table.setItem(row, 3, status)
            if selected is not None and flight.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        writable = program is not None and not program.archived
        closed = "This program is archived. It can only be read."
        missing = "Open or create a program on the Program screen first."
        self.notice.setText("" if writable else closed if program else missing)
        self.new_button.setEnabled(writable)
        self._show_selected()

    def selected(self) -> Flight | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._flights):
            return None
        return self._flights[rows[0].row()]

    def _selected_row(self) -> int | None:
        flight, rows = self.selected(), self.cards.selectionModel().selectedRows()
        if flight is None or not rows or rows[0].row() >= len(flight.items):
            return None
        return rows[0].row()

    def _show_selected(self) -> None:
        flight = self.selected()
        items = flight.items if flight else ()
        self.cards.blockSignals(True)
        self.cards.clearSelection()
        self.cards.setRowCount(len(items))
        for row, item in enumerate(items):
            point = item.card.point
            texts = [str(row + 1), item.card.number, f"{point.number}: {point.content.title}"]
            for column, text in enumerate(texts):
                self.cards.setItem(row, column, QTableWidgetItem(text))
            risk = item.card.risk
            self.cards.setItem(
                row,
                3,
                coloured_item(risk.name.capitalize(), RISK_COLOURS[risk])
                if risk
                else QTableWidgetItem("Not rated"),
            )
            self.cards.setItem(row, 4, _state_item(item))
        self.cards.blockSignals(False)
        if flight is None:
            self.heading.setText("Select a flight to see its test sequence.")
            self.warnings.setText("")
        else:
            who = f"{flight.aircraft.name}. Pilot {flight.pilot}, FTE {flight.fte}"
            self.heading.setText(f"Flight {flight.number}: {who}")
            blocked = [f"Blocked: {item.blocked}" for item in items if item.blocked]
            lines = [*blocked, *flight.warnings, *flight.buildup_warnings]
            if flight.buildup_warnings and flight.buildup_acknowledged_by:
                name = flight.buildup_acknowledged_by
                lines.append(f"Build-up warning acknowledged by {name}.")
            self.warnings.setText("\n".join(lines))
        self.warnings.setVisible(bool(self.warnings.text()))
        self._update_buttons()

    def _update_buttons(self) -> None:
        flight, program, row = self.selected(), self._context.program, self._selected_row()
        writable = flight is not None and program is not None and not program.archived
        is_open = writable and flight is not None and not flight.closed
        count = len(flight.items) if flight else 0
        for button in (
            self.edit_button,
            self.add_button,
            self.remove_button,
            self.up_button,
            self.down_button,
        ):
            button.setVisible(is_open)
        self.pdf_button.setVisible(flight is not None)
        self.remove_button.setEnabled(row is not None)
        self.up_button.setEnabled(row is not None and row > 0)
        self.down_button.setEnabled(row is not None and row < count - 1)
        self.acknowledge_button.setVisible(
            is_open and flight is not None and flight.needs_acknowledgement
        )

    def _new(self) -> None:
        program = self._context.program
        if program is not None and (actor := ensure_actor(self._context, self)):
            FlightDialog(self._context, actor, program, parent=self).exec()

    def _edit(self) -> None:
        flight, program = self.selected(), self._context.program
        if flight and program and (actor := ensure_actor(self._context, self)):
            FlightDialog(self._context, actor, program, flight, self).exec()

    def _add_cards(self) -> None:
        flight, program = self.selected(), self._context.program
        if flight and program and (actor := ensure_actor(self._context, self)):
            AddCardsDialog(self._context, actor, program, flight, self).exec()

    def _change(self, action: Callable[[Flight, Actor], None]) -> None:
        flight = self.selected()
        if flight is not None and (actor := ensure_actor(self._context, self)):
            try:
                action(flight, actor)
            except FtmsError as error:
                QMessageBox.warning(self, f"Flight {flight.number}", str(error))
            self._context.refresh()

    def _acknowledge(self) -> None:
        self._change(
            lambda flight, actor: self._context.flights.acknowledge_buildup(flight.id, actor)
        )

    def _remove(self) -> None:
        row = self._selected_row()
        if row is not None:
            self._change(
                lambda flight, actor: self._context.flights.remove_card(
                    flight.id, flight.items[row].card.id, actor
                )
            )

    def _move(self, step: int) -> None:
        row = self._selected_row()
        if row is None:
            return

        def move(flight: Flight, actor: Actor) -> None:
            ids = [item.card.id for item in flight.items]
            ids.insert(row + step, ids.pop(row))
            self._context.flights.reorder(flight.id, ids, actor)

        self._change(move)
        self.cards.selectRow(row + step)

    def _export(self) -> None:
        flight, program = self.selected(), self._context.program
        if flight is None or program is None:
            return
        title = f"Sequence PDF, flight {flight.number}"
        try:
            checked = self._context.flights.for_document(flight.id)
        except FtmsError as error:
            QMessageBox.warning(self, title, str(error))
            return
        save_document(
            self,
            title,
            f"Flight {flight.number} sequence.pdf",
            "PDF (*.pdf)",
            lambda path: write_sequence_pdf(path, program, checked),
        )


class FlightDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        flight: Flight | None = None,
        parent: QWidget | None = None,
    ) -> None:
        title = f"Edit flight {flight.number}" if flight else "New flight"
        super().__init__(title, "Save", parent)
        self._context, self._actor, self._program, self._flight = context, actor, program, flight
        self.number = QLineEdit(flight.number if flight else "")
        self.number.setPlaceholderText("For example F001")
        today = QDate.currentDate()
        planned = flight.planned_date if flight else None
        self.date = QDateEdit(QDate(planned.year, planned.month, planned.day) if planned else today)
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        self.configuration = configuration_choice(
            context.programs.configurations(program.id), flight.configuration_id if flight else None
        )
        self.aircraft = QComboBox()
        for item in program.aircraft:
            self.aircraft.addItem(item.name, item.id)
        self.aircraft.setPlaceholderText("Choose…")
        only = 0 if len(program.aircraft) == 1 else -1
        chosen = self.aircraft.findData(flight.aircraft.id) if flight else only
        self.aircraft.setCurrentIndex(chosen)
        pilots = context.crew.names(CrewFunction.PILOT)
        engineers = context.crew.names(CrewFunction.FTE)
        self.pilot = crew_choice(pilots, flight.pilot if flight else "", "pilots")
        self.copilot = crew_choice(
            pilots, flight.copilot if flight else "", "pilots", optional=True
        )
        suggested = actor.name if actor.name in engineers else ""
        self.fte = crew_choice(
            engineers, flight.fte if flight else suggested, "flight test engineers"
        )
        self.form.addRow("Flight number", self.number)
        self.form.addRow("Planned date", self.date)
        self.form.addRow("Aircraft", self.aircraft)
        self.form.addRow("Configuration", self.configuration)
        self.form.addRow("Pilot", self.pilot)
        self.form.addRow("Co-pilot", self.copilot)
        self.form.addRow("Flight test engineer", self.fte)

    def save(self) -> bool:
        content = build(
            FlightInput,
            flight_number=self.number.text(),
            planned_date=self.date.date().toPython(),
            aircraft_id=self.aircraft.currentData(),
            configuration_id=self.configuration.currentData(),
            pilot=self.pilot.currentData(),
            copilot=self.copilot.currentData(),
            fte=self.fte.currentData(),
        )
        if self._flight is None:
            self._context.flights.create(self._program.id, content, self._actor)
        else:
            self._context.flights.update(self._flight.id, content, self._actor)
        self._context.refresh()
        return True


class AddCardsDialog(FormDialog):
    """Cards to add. Cards that are not approved are listed too, and refused by the gate."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        flight: Flight,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Add cards to flight {flight.number}", "Add selected", parent)
        self._context, self._actor, self._flight = context, actor, flight
        waiting = (TestPointStatus.PLANNED, TestPointStatus.READY)
        used = {item.card.id for item in flight.items}
        self.offered: list[Card] = [
            card
            for card in context.cards.find(program.id)
            if card.point.status in waiting and card.id not in used
        ]
        self.table = record_table(["Card", "Test point", "Hazard analysis"], stretch=1)
        self.table.setMinimumHeight(260)
        self.table.setRowCount(len(self.offered))
        for row, card in enumerate(self.offered):
            name = QTableWidgetItem(card.number)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            name.setCheckState(Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, name)
            text = f"{card.point.number}: {card.point.content.title}"
            self.table.setItem(row, 1, QTableWidgetItem(text))
            colours = APPROVED_COLOURS if card.approved else NOT_APPROVED_COLOURS
            self.table.setItem(row, 2, coloured_item(card.ftha_text, colours))
        self.form.addRow(self.table)
        if not self.offered:
            self.show_message("No test cards are waiting to be flown.")
        self.resize(760, 420)

    def save(self) -> bool:
        chosen = [
            (row, card)
            for row, card in enumerate(self.offered)
            if (cell := self.table.item(row, 0)) and cell.checkState() is Qt.CheckState.Checked
        ]
        if not chosen:
            raise ValidationError("Tick at least one card.")
        problems = []
        for row, card in chosen:
            try:
                self._context.flights.add_card(self._flight.id, card.id, self._actor)
            except FtmsError as error:
                problems.append(f"{card.number} not added. {error}")
            else:
                self.table.setRowHidden(row, True)
                if cell := self.table.item(row, 0):
                    cell.setCheckState(Qt.CheckState.Unchecked)
        self._context.refresh()
        if problems:
            raise ValidationError(*problems)
        return True


def _state_item(item: SequenceItem) -> QTableWidgetItem:
    if item.blocked:
        return coloured_item("FTHA not approved", NOT_APPROVED_COLOURS)
    if item.result:
        return QTableWidgetItem(f"Logged: {item.result}")
    return coloured_item("Cleared to fly", APPROVED_COLOURS)
