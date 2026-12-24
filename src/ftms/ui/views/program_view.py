"""Program screen: details, configurations, limits and risk matrix (SRS section 3.1)."""

import sqlite3
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.risk import Probability, Severity
from ftms.domain.units import from_si
from ftms.services.programs import Configuration, Program
from ftms.services.sample import NAME as SAMPLE_NAME
from ftms.services.sample import load_sample
from ftms.ui.context import AppContext
from ftms.ui.theme import RISK_COLOURS, coloured_item, make_primary
from ftms.ui.views.program_dialogs import (
    ConfigurationDialog,
    LimitsDialog,
    ProgramDialog,
    RiskMatrixDialog,
    limit_labels,
    probability_label,
    severity_label,
)
from ftms.ui.widgets.actor_dialog import ensure_actor


class ProgramView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._configurations: list[Configuration] = []

        self.selector = QComboBox()
        self.selector.setMinimumWidth(280)
        self.selector.setPlaceholderText("No program open")
        self.selector.activated.connect(self._open_selected)
        self.new_button = QPushButton("New program…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new_program)
        self.archive_button = QPushButton("Archive…")
        self.archive_button.clicked.connect(self._archive)
        self.sample_button = QPushButton("Load sample program")
        self.sample_button.clicked.connect(self._load_sample)
        self.backup_button = QPushButton("Back up…")
        self.backup_button.setToolTip("Saves all programs to a single file.")
        self.backup_button.clicked.connect(self._back_up)
        top = QHBoxLayout()
        top.addWidget(self.selector)
        top.addWidget(self.new_button)
        top.addWidget(self.sample_button)
        top.addStretch()
        top.addWidget(self.backup_button)
        top.addWidget(self.archive_button)

        self.notice = QLabel()
        self.notice.setObjectName("notice")

        self.details = _read_only_form()
        self.edit_button = QPushButton("Edit details…")
        self.edit_button.clicked.connect(self._edit_details)

        self.configurations = _table(["Name", "Description"])
        self.configurations.doubleClicked.connect(self._edit_configuration)
        self.configurations.itemSelectionChanged.connect(self._update_buttons)
        self.add_configuration_button = QPushButton("Add configuration…")
        self.add_configuration_button.clicked.connect(self._add_configuration)
        self.edit_configuration_button = QPushButton("Edit configuration…")
        self.edit_configuration_button.clicked.connect(self._edit_configuration)

        self.limits = _read_only_form()
        self.limits_button = QPushButton("Edit limits…")
        self.limits_button.clicked.connect(self._edit_limits)

        self.matrix = _table([severity_label(severity) for severity in Severity])
        self.matrix.verticalHeader().show()
        self.matrix.setRowCount(len(Probability))
        self.matrix.setVerticalHeaderLabels([probability_label(p) for p in Probability])
        self.matrix.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.matrix_button = QPushButton("Edit risk matrix…")
        self.matrix_button.clicked.connect(self._edit_matrix)

        self.tabs = QTabWidget()
        self.tabs.addTab(_page(self.details, self.edit_button), "Details")
        self.tabs.addTab(
            _page(
                self.configurations, self.add_configuration_button, self.edit_configuration_button
            ),
            "Configurations",
        )
        self.tabs.addTab(_page(self.limits, self.limits_button), "Limits")
        self.tabs.addTab(_page(self.matrix, self.matrix_button), "Risk matrix")

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(self.tabs, stretch=1)
        layout.addStretch()  # keeps the notice at the top while the tabs are hidden

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        self.selector.clear()
        for item in self._context.programs.all():
            suffix = " (archived)" if item.archived else ""
            self.selector.addItem(item.details.name + suffix, item.id)
        self.sample_button.setVisible(self.selector.findText(SAMPLE_NAME) < 0)
        self.selector.setCurrentIndex(self.selector.findData(program.id) if program else -1)

        self.tabs.setVisible(program is not None)
        if program is None:
            self.notice.setText("Create a program to start.")
        elif program.archived:
            self.notice.setText("This program is archived. It can only be read.")
        self.notice.setVisible(program is None or program.archived)
        if program is not None:
            self._show_program(program)
        self._update_buttons()

    def _load_sample(self) -> None:
        try:
            self._context.open_program(load_sample(self._context.services))
        except FtmsError as error:
            QMessageBox.warning(self, "Sample program", str(error))

    def _back_up(self) -> None:
        name = f"FTMS backup {date.today().isoformat()}.db"
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Back up", str(Path.home() / name), "FTMS database (*.db)"
        )
        if not chosen:
            return
        try:
            self._context.backup.write(Path(chosen))
        except (FtmsError, OSError, sqlite3.Error) as error:
            QMessageBox.warning(self, "Back up", f"The backup was not saved: {error}")
        else:
            QMessageBox.information(self, "Back up", f"All programs were saved to {chosen}.")

    def _show_program(self, program: Program) -> None:
        details = program.details
        _fill_form(
            self.details,
            [
                ("Program name", details.name),
                ("Aircraft type", details.aircraft_type),
                ("Serial or registration", details.aircraft_serial),
                ("Description", details.description),
                ("Objectives", details.objectives),
                ("Units", details.unit_system.value),
            ],
        )

        self._configurations = self._context.programs.configurations(program.id)
        self.configurations.setRowCount(len(self._configurations))
        for row, configuration in enumerate(self._configurations):
            self.configurations.setItem(row, 0, QTableWidgetItem(configuration.name))
            self.configurations.setItem(row, 1, QTableWidgetItem(configuration.description))

        limits = self._context.programs.limits(program.id)
        rows = []
        for name, label, quantity in limit_labels(details.unit_system):
            value = getattr(limits, name)
            if value is None:
                text = ""
            elif quantity is None:
                text = f"{value:g}"
            else:
                text = f"{from_si(value, quantity, details.unit_system):,.0f}"
            rows.append((label, text))
        _fill_form(self.limits, rows)

        probabilities = list(Probability)
        for (severity, probability), level in self._context.programs.risk_matrix(
            program.id
        ).items():
            cell = coloured_item(level.name.capitalize(), RISK_COLOURS[level])
            self.matrix.setItem(probabilities.index(probability), int(severity) - 1, cell)

    def _update_buttons(self) -> None:
        program = self._context.program
        editable = program is not None and not program.archived
        for button in (
            self.archive_button,
            self.edit_button,
            self.add_configuration_button,
            self.limits_button,
            self.matrix_button,
        ):
            button.setEnabled(editable)
        selected = self._selected_configuration() is not None
        self.edit_configuration_button.setEnabled(editable and selected)

    def _selected_configuration(self) -> Configuration | None:
        rows = self.configurations.selectionModel().selectedRows()
        return self._configurations[rows[0].row()] if rows else None

    def _open_selected(self) -> None:
        self._context.open_program(self.selector.currentData())

    def _new_program(self) -> None:
        actor = ensure_actor(self._context, self)
        if actor is not None:
            ProgramDialog(self._context, actor, parent=self).exec()

    def _ready_to_edit(self) -> tuple[Program, Actor] | None:
        """The open program and the actor, or None when nothing can be edited."""
        program = self._context.program
        if program is None or program.archived:
            return None
        actor = ensure_actor(self._context, self)
        return None if actor is None else (program, actor)

    def _edit_details(self) -> None:
        if ready := self._ready_to_edit():
            program, actor = ready
            ProgramDialog(self._context, actor, program, self).exec()

    def _add_configuration(self) -> None:
        if ready := self._ready_to_edit():
            program, actor = ready
            ConfigurationDialog(self._context, actor, program, parent=self).exec()

    def _edit_configuration(self) -> None:
        configuration = self._selected_configuration()
        if configuration is not None and (ready := self._ready_to_edit()):
            program, actor = ready
            ConfigurationDialog(self._context, actor, program, configuration, self).exec()

    def _edit_limits(self) -> None:
        if ready := self._ready_to_edit():
            program, actor = ready
            LimitsDialog(self._context, actor, program, self).exec()

    def _edit_matrix(self) -> None:
        if ready := self._ready_to_edit():
            program, actor = ready
            RiskMatrixDialog(self._context, actor, program, self).exec()

    def _archive(self) -> None:
        ready = self._ready_to_edit()
        if ready is None:
            return
        program, actor = ready
        answer = QMessageBox.question(
            self,
            "Archive program",
            f"Archive {program.details.name}? It can still be read, but not changed or restored.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._context.programs.archive(program.id, actor)
        except FtmsError as error:
            QMessageBox.warning(self, "Archive program", str(error))
        self._context.refresh()


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def _page(content: QTableWidget | QFormLayout, *buttons: QPushButton) -> QWidget:
    page = QWidget()
    layout = QVBoxLayout(page)
    if isinstance(content, QFormLayout):
        layout.addLayout(content)
        layout.addStretch()
    else:
        layout.addWidget(content)
    row = QHBoxLayout()
    for button in buttons:
        row.addWidget(button)
    row.addStretch()
    layout.addLayout(row)
    return page


def _read_only_form() -> QFormLayout:
    """A form whose values use the full width. The macOS default cuts long text off."""
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return form


def _fill_form(form: QFormLayout, rows: list[tuple[str, str]]) -> None:
    while form.rowCount():
        form.removeRow(0)
    for label, text in rows:
        value = QLabel(text or "Not set")
        value.setTextFormat(Qt.TextFormat.PlainText)
        value.setWordWrap(True)
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(f"{label}:", value)
