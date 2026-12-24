"""Preview of requirements read from a PDF, before anything is saved (SRS-FTR-009)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTableWidgetItem, QWidget

from ftms.domain.people import Actor
from ftms.domain.requirements import Discipline, Priority
from ftms.domain.units import Quantity, format_quantity
from ftms.services.conditions import proposal_text
from ftms.services.numbers import imported_number, short_name
from ftms.services.programs import Program
from ftms.services.requirement_import import (
    SourceDocument,
    guess_discipline,
    guess_technique,
    imported_requirement,
    number_tests,
    propose_points,
)
from ftms.ui.context import AppContext
from ftms.ui.widgets.forms import FormDialog, choice
from ftms.ui.widgets.records import record_table

_TECHNIQUE = 2
_NUMBER = 4
_CHECKED = Qt.CheckState.Checked


class ImportDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        document: SourceDocument,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Import requirements from PDF", "Import", parent)
        self._context, self._actor, self._program = context, actor, program
        self._document = document
        imported = context.requirements.imported(program.id)
        # The technique does not change the split, so the preview needs only one of each.
        self._proposals = [propose_points(item, "?") for item in document.requirements]
        self.discipline = choice(Discipline, guess_discipline(document.team))
        self.priority = choice(Priority, Priority.HIGH)
        # Tests imported before from this document have given it its ID.
        known = context.requirements.document_names(program.id).get(document.document_id)
        self.short_name = QLineEdit(known or short_name(document.document_id))
        self.short_name.setEnabled(known is None)
        self._numbers = number_tests(document)
        self._new_rows: list[int] = []
        self.requester = QLineEdit(document.team or actor.name)

        self.requirements = record_table(
            ["ID in the PDF", "Title", "Technique", "Points", "ID in this program"], stretch=1
        )
        self.requirements.setRowCount(len(document.requirements))
        self.techniques: list[QComboBox] = []
        for row, item in enumerate(document.requirements):
            number = imported.get((document.document_id, item.reference))
            entry = QTableWidgetItem(item.reference)
            if number is None:
                entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                entry.setCheckState(_CHECKED)
            self.requirements.setItem(row, 0, entry)
            title = QTableWidgetItem(item.title)
            title.setToolTip(item.title)
            self.requirements.setItem(row, 1, title)
            technique = self._technique_choice(item.title)
            technique.setEnabled(number is None)
            self.techniques.append(technique)
            self.requirements.setCellWidget(row, _TECHNIQUE, technique)
            count = len(self._proposals[row])
            self.requirements.setItem(row, 3, QTableWidgetItem(str(count)))
            self.requirements.setItem(row, _NUMBER, QTableWidgetItem(f"{number} (already here)"))
            if number is None:
                self._new_rows.append(row)
        self._show_numbers()
        self.requirements.setMinimumHeight(290)

        self.points_label = QLabel()
        self.points = record_table(
            ["Condition", "Title", "This point", "Altitude", "Weight", "CG", "Program limits"],
            stretch=1,
        )
        self.points.setMinimumHeight(220)

        self.form.addRow("Document", QLabel(document.document_id))
        self.form.addRow("Requirement ID", self.short_name)
        self.form.addRow("Requester", self.requester)
        self.form.addRow("Discipline", self.discipline)
        self.form.addRow("Priority", self.priority)
        self.form.addRow(self.requirements)
        self.form.addRow(self.points_label)
        self.form.addRow(self.points)
        self.short_name.textChanged.connect(self._show_numbers)
        self.requirements.itemSelectionChanged.connect(self._show_points)
        self.requirements.itemChanged.connect(self._show_total)
        self.requirements.selectRow(0)
        self._show_total()
        self.resize(980, 800)

    def _technique_choice(self, title: str) -> QComboBox:
        box = QComboBox()
        for technique in self._context.library.techniques():
            box.addItem(f"{technique.name} ({technique.code})", technique.code)
        box.setPlaceholderText("Choose…")
        box.setCurrentIndex(box.findData(guess_technique(title)))
        return box

    def _show_numbers(self) -> None:
        """Show the ID that each new test will get."""
        name = self.short_name.text().strip().upper()
        for row in self._new_rows:
            number = self._numbers[self._document.requirements[row].reference]
            self.requirements.setItem(row, _NUMBER, QTableWidgetItem(imported_number(name, number)))

    def _chosen(self) -> list[int]:
        rows = range(self.requirements.rowCount())
        return [row for row in rows if self._entry(row).checkState() is _CHECKED]

    def _entry(self, row: int) -> QTableWidgetItem:
        entry = self.requirements.item(row, 0)
        assert entry is not None
        return entry

    def _show_total(self) -> None:
        chosen = self._chosen()
        count = sum(len(self._proposals[row]) for row in chosen)
        self.save_button.setText(f"Import {len(chosen)} tests")
        self.save_button.setEnabled(bool(chosen))
        if chosen:
            self.show_message(
                f"Nothing is saved yet. One requirement with {len(chosen)} tests will be stored as "
                f"Submitted. Its {count} test points are created when you accept the tests."
            )
        else:
            self.show_message("Tick at least one new test to import.")

    def _show_points(self) -> None:
        rows = self.requirements.selectionModel().selectedRows()
        if not rows:
            return
        index = rows[0].row()
        item, points = self._document.requirements[index], self._proposals[index]
        units = self._program.details.unit_system
        all_warnings = self._context.points.limit_warnings(self._program.id, points)
        self.points_label.setText(f"Proposed test points of {item.reference}")
        self.points.setRowCount(len(points))
        for row, (point, warnings) in enumerate(zip(points, all_warnings, strict=True)):
            altitude = point.alt_m
            texts = [
                point.condition_ref.rpartition(" / ")[2],
                point.title,
                proposal_text(point, units),
                "" if altitude is None else format_quantity(altitude, Quantity.ALTITUDE, units),
                point.weight_label or "",
                point.cg_label or "",
                " ".join(warnings) or "No warning",
            ]
            for column, text in enumerate(texts):
                cell = QTableWidgetItem(text)
                cell.setToolTip(point.test_conditions if column < 3 else text)
                self.points.setItem(row, column, cell)

    def save(self) -> bool:
        chosen = self._chosen()
        for row in chosen:
            if self.techniques[row].currentData() is None:
                self.requirements.selectRow(row)
                reference = self._document.requirements[row].reference
                self.show_message(f"Choose a technique for {reference}.")
                return False
        items = [
            imported_requirement(
                self._document,
                self._document.requirements[row],
                self.short_name.text(),
                self.techniques[row].currentData(),
                self.discipline.currentData(),
                self.priority.currentData(),
                self.requester.text(),
            )
            for row in chosen
        ]
        self._context.requirements.submit_imported(self._program.id, items, self._actor)
        self._context.refresh()
        return True
