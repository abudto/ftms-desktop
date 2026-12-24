"""Hazard library screen: browse, add, edit and retire hazards (SRS section 3.5)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.envelope import Region
from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.risk import Probability, Severity
from ftms.services.inputs import LibraryHazardInput, build
from ftms.services.library import ALL_TECHNIQUES, LibraryHazard
from ftms.ui.context import AppContext
from ftms.ui.theme import make_primary
from ftms.ui.views.hazard_dialogs import rating_choice
from ftms.ui.views.program_dialogs import probability_label, severity_label
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.forms import FormDialog, row_of, text_area
from ftms.ui.widgets.records import NOT_SPECIFIED, fields_html, record_table, text_html


class LibraryView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._hazards: list[LibraryHazard] = []
        self.show_retired = QCheckBox("Show retired hazards")
        self.show_retired.toggled.connect(self.refresh)
        self.new_button = QPushButton("New library hazard…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(self.show_retired)
        top.addStretch()
        top.addWidget(self.new_button)

        self.table = record_table(["ID", "Hazard", "Techniques", "Version"], stretch=1)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.detail = QTextBrowser()
        self.retire_button = QPushButton("Retire…")
        self.retire_button.clicked.connect(self._retire)
        self.edit_button = QPushButton("Edit…")
        self.edit_button.clicked.connect(self._edit)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.retire_button)
        actions.addWidget(self.edit_button)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.detail)
        right_layout.addLayout(actions)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(right)
        splitter.setSizes([580, 420])
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter, stretch=1)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        selected = self.selected()
        self._hazards = self._context.library.hazards(self.show_retired.isChecked())
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._hazards))
        for row, hazard in enumerate(self._hazards):
            name = hazard.description if hazard.active else f"{hazard.description} (retired)"
            texts = [hazard.number, name, ", ".join(hazard.techniques), str(hazard.version)]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
            if selected is not None and hazard.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self._show_selected()

    def selected(self) -> LibraryHazard | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._hazards):
            return None
        return self._hazards[rows[0].row()]

    def _show_selected(self) -> None:
        hazard = self.selected()
        active = hazard is not None and hazard.active
        self.edit_button.setVisible(active)
        self.retire_button.setVisible(active)
        if hazard is None:
            self.detail.setPlainText("Select a hazard to see it here.")
            return
        rows = [
            ("Version", str(hazard.version)),
            ("Causes", hazard.causes),
            ("Effects", hazard.effects),
            ("Mitigations", hazard.mitigations),
            ("Emergency procedures", hazard.emergency_procedures),
            ("Default severity", severity_label(hazard.severity)),
            ("Default probability", probability_label(hazard.probability)),
            ("Techniques", ", ".join(hazard.techniques)),
            ("Envelope regions", ", ".join(hazard.regions) or "Any"),
            ("Flight phases", ", ".join(hazard.phases) or NOT_SPECIFIED),
            ("Aircraft categories", ", ".join(hazard.categories) or NOT_SPECIFIED),
            ("Systems", ", ".join(hazard.systems) or NOT_SPECIFIED),
        ]
        title = f"{hazard.number}: {text_html(hazard.description)}"
        self.detail.setHtml(f"<h3>{title}</h3>{fields_html(rows)}")

    def _new(self) -> None:
        if actor := ensure_actor(self._context, self):
            LibraryHazardDialog(self._context, actor, parent=self).exec()

    def _edit(self) -> None:
        hazard = self.selected()
        if hazard is not None and (actor := ensure_actor(self._context, self)):
            LibraryHazardDialog(self._context, actor, hazard, self).exec()

    def _retire(self) -> None:
        hazard = self.selected()
        if hazard is None:
            return
        actor = ensure_actor(self._context, self)
        question = f"Retire {hazard.number}? It will no longer be suggested, but stays stored."
        yes = QMessageBox.StandardButton.Yes
        if actor and QMessageBox.question(self, "Retire hazard", question) == yes:
            try:
                self._context.library.retire(hazard.id, actor)
            except FtmsError as error:
                QMessageBox.warning(self, hazard.number, str(error))
            self._context.refresh()


class LibraryHazardDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        hazard: LibraryHazard | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            f"Edit {hazard.number}" if hazard else "New library hazard", "Save", parent
        )
        self._context, self._actor, self._hazard = context, actor, hazard
        self.description = QLineEdit(hazard.description if hazard else "")
        self.causes = text_area(hazard.causes if hazard else "")
        self.effects = text_area(hazard.effects if hazard else "")
        self.mitigations = text_area(hazard.mitigations if hazard else "")
        self.emergency = text_area(hazard.emergency_procedures if hazard else "")
        self.severity = rating_choice(
            [(severity_label(item), item) for item in Severity], hazard.severity if hazard else None
        )
        self.probability = rating_choice(
            [(probability_label(item), item) for item in Probability],
            hazard.probability if hazard else None,
        )
        techniques = [(ALL_TECHNIQUES, "All techniques")]
        techniques += [(item.code, item.name) for item in context.library.techniques()]
        self.techniques = _checks(techniques, hazard.techniques if hazard else ())
        regions = [(item.value, item.value) for item in Region]
        self.regions = _checks(regions, hazard.regions if hazard else ())
        self.phases = _words(hazard.phases if hazard else (), "Climb, Cruise")
        self.categories = _words(hazard.categories if hazard else (), "Business jet")
        self.systems = _words(hazard.systems if hazard else (), "Engine, Fuel")
        self.form.addRow("Hazard", self.description)
        self.form.addRow("Typical causes", self.causes)
        self.form.addRow("Typical effects", self.effects)
        self.form.addRow("Typical mitigations", self.mitigations)
        self.form.addRow("Emergency procedures", self.emergency)
        self.form.addRow("Default rating", row_of([self.severity, self.probability]))
        self.form.addRow("Techniques", self.techniques)
        self.form.addRow("Envelope regions", self.regions)
        self.form.addRow("Flight phases", self.phases)
        self.form.addRow("Aircraft categories", self.categories)
        self.form.addRow("Systems", self.systems)
        self.resize(680, 700)

    def save(self) -> bool:
        content = build(
            LibraryHazardInput,
            description=self.description.text(),
            causes=self.causes.toPlainText(),
            effects=self.effects.toPlainText(),
            mitigations=self.mitigations.toPlainText(),
            emergency_procedures=self.emergency.toPlainText(),
            severity=self.severity.currentData(),
            probability=self.probability.currentData(),
            techniques=_checked(self.techniques),
            regions=_checked(self.regions),
            phases=_split(self.phases),
            categories=_split(self.categories),
            systems=_split(self.systems),
        )
        if self._hazard is None:
            self._context.library.add(content, self._actor)
        else:
            self._context.library.update(self._hazard.id, content, self._actor)
        self._context.refresh()
        return True


def _checks(options: list[tuple[str, str]], selected: tuple[str, ...]) -> QListWidget:
    box = QListWidget()
    box.setFixedHeight(84)
    for value, text in options:
        entry = QListWidgetItem(text)
        entry.setData(Qt.ItemDataRole.UserRole, value)
        entry.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        checked = value in selected
        entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        box.addItem(entry)
    return box


def _checked(box: QListWidget) -> tuple[str, ...]:
    entries = [box.item(row) for row in range(box.count())]
    return tuple(
        sorted(
            entry.data(Qt.ItemDataRole.UserRole)
            for entry in entries
            if entry.checkState() is Qt.CheckState.Checked
        )
    )


def _words(values: tuple[str, ...], example: str) -> QLineEdit:
    field = QLineEdit(", ".join(values))
    field.setPlaceholderText(f"Optional, separate with commas, for example {example}")
    return field


def _split(field: QLineEdit) -> tuple[str, ...]:
    return tuple(sorted({word.strip() for word in field.text().split(",")} - {""}))
