"""Preview of requirements read from a PDF, before anything is saved (SRS-FTR-009)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHeaderView, QLabel, QLineEdit, QTableWidgetItem, QWidget

from ftms.domain.people import Actor
from ftms.domain.requirements import Priority
from ftms.domain.units import Quantity, format_quantity
from ftms.services.conditions import proposal_text
from ftms.services.numbers import imported_number, short_name
from ftms.services.programs import Program
from ftms.services.requirement_import import (
    ListKey,
    ListKind,
    SourceDocument,
    guess_discipline,
    guess_technique,
    imported_requirement,
    number_tests,
    propose_points,
    value_lists,
)
from ftms.ui.context import AppContext
from ftms.ui.widgets.forms import FormDialog, choice, technique_choice, typed_choice
from ftms.ui.widgets.records import record_table

_TECHNIQUE = 2
_NUMBER = 4
_CHECKED = Qt.CheckState.Checked
_COUNT = 3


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
        # The technique does not change the points, so the preview works without it.
        self._proposals = [propose_points(item, "") for item in document.requirements]
        self._lists = [value_lists(item) for item in document.requirements]
        self._together: list[set[ListKey]] = [set() for _ in document.requirements]
        disciplines = context.requirements.disciplines()
        suggested = guess_discipline(document.team, disciplines)
        self.discipline = typed_choice(disciplines, suggested, "Choose or type")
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
        techniques = context.points.techniques()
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
            technique = technique_choice(techniques, guess_technique(item.title) or "")
            technique.setEnabled(number is None)
            self.techniques.append(technique)
            self.requirements.setCellWidget(row, _TECHNIQUE, technique)
            count = len(self._proposals[row])
            self.requirements.setItem(row, _COUNT, QTableWidgetItem(str(count)))
            self.requirements.setItem(row, _NUMBER, QTableWidgetItem(f"{number} (already here)"))
            if number is None:
                self._new_rows.append(row)
        self._show_numbers()
        self.requirements.setMinimumHeight(250)
        self.requirements.setColumnWidth(_TECHNIQUE, 200)

        self.splits_label = QLabel()
        self.splits = record_table(["Condition", *ListKind], stretch=1)
        self.splits.setMinimumHeight(150)
        for column in range(1, self.splits.columnCount()):
            self.splits.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.Stretch
            )

        self.points_label = QLabel()
        self.points = record_table(
            ["Condition", "Title", "This point", "Altitude", "Weight", "CG", "Program limits"],
            stretch=1,
        )
        self.points.setMinimumHeight(200)

        self.form.addRow("Document", QLabel(document.document_id))
        self.form.addRow("Requirement ID", self.short_name)
        self.form.addRow("Requester", self.requester)
        self.form.addRow("Discipline", self.discipline)
        self.form.addRow("Priority", self.priority)
        self.form.addRow(self.requirements)
        self.form.addRow(self.splits_label)
        self.form.addRow(self.splits)
        self.form.addRow(self.points_label)
        self.form.addRow(self.points)
        self.short_name.textChanged.connect(self._show_numbers)
        self.requirements.itemSelectionChanged.connect(self._show_test)
        self.splits.itemChanged.connect(self._change_split)
        self.requirements.itemChanged.connect(self._show_total)
        self.requirements.selectRow(0)
        self._show_total()
        self.resize(1020, 900)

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

    def _selected(self) -> int | None:
        rows = self.requirements.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _show_test(self) -> None:
        index = self._selected()
        if index is not None:
            self._show_splits(index)
            self._show_points(index)

    def _show_splits(self, index: int) -> None:
        """The lists found in each condition, with a tick when they are split into points."""
        item, lists = self._document.requirements[index], self._lists[index]
        self.splits_label.setText(
            f"Lists of values in {item.reference}: untick one to keep its values in one test point"
            if lists
            else f"{item.reference} has no lists of values: each condition is one test point"
        )
        self.splits.blockSignals(True)
        self.splits.setRowCount(len(item.conditions))
        for row, cells in enumerate(item.conditions):
            self.splits.setItem(row, 0, QTableWidgetItem(next(iter(cells.values()))))
            for column, kind in enumerate(ListKind, start=1):
                cell = QTableWidgetItem()
                if (row, kind) in lists:
                    text = " | ".join(lists[row, kind])
                    cell = QTableWidgetItem(text)
                    cell.setToolTip(text)
                    if index in self._new_rows:
                        cell.setFlags(cell.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                        joined = (row, kind) in self._together[index]
                        cell.setCheckState(Qt.CheckState.Unchecked if joined else _CHECKED)
                self.splits.setItem(row, column, cell)
        self.splits.blockSignals(False)

    def _change_split(self, cell: QTableWidgetItem) -> None:
        index = self._selected()
        if index is None or cell.column() == 0:
            return
        key = (cell.row(), list(ListKind)[cell.column() - 1])
        if cell.checkState() is _CHECKED:
            self._together[index].discard(key)
        else:
            self._together[index].add(key)
        source = self._document.requirements[index]
        self._proposals[index] = propose_points(source, "", self._together[index])
        count = str(len(self._proposals[index]))
        self.requirements.setItem(index, _COUNT, QTableWidgetItem(count))
        self._show_total()
        self._show_points(index)

    def _show_points(self, index: int) -> None:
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
        items = [
            imported_requirement(
                self._document,
                self._document.requirements[row],
                self.short_name.text(),
                self.techniques[row].currentText(),
                self.discipline.currentText(),
                self.priority.currentData(),
                self.requester.text(),
                self._together[row],
            )
            for row in chosen
        ]
        self._context.requirements.submit_imported(self._program.id, items, self._actor)
        self._context.refresh()
        return True
