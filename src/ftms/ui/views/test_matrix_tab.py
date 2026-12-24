"""The test matrix on the Test points screen (SRS-TP-012)."""

from collections.abc import Sequence

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ftms.documents.csv_export import write_table_csv
from ftms.domain.units import UnitSystem
from ftms.services.test_matrix import JOINED_CONDITIONS, Matrix, build_matrix
from ftms.services.test_points import Point
from ftms.ui.context import AppContext
from ftms.ui.theme import POINT_COLOURS, coloured_item
from ftms.ui.widgets.export import save_document
from ftms.ui.widgets.records import record_table

_MAX_WIDTH = 230
_JOINED_WIDTH = 520  # for the column that holds all conditions together


class MatrixTab(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._name = ""
        self.matrix: Matrix | None = None
        self.export_button = QPushButton("Export these rows…")
        self.export_button.setToolTip("The rows and columns shown below")
        self.export_button.clicked.connect(self._export_shown)
        self.program_button = QPushButton("Export whole program…")
        self.program_button.setToolTip("All test points of this program, whatever the filters")
        self.program_button.clicked.connect(self._export_program)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.export_button)
        top.addWidget(self.program_button)
        self.table = record_table([""], stretch=0)
        self.table.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, stretch=1)

    def show_points(self, points: Sequence[Point], name: str, one_requirement: bool) -> None:
        """Show the points that the filters of the screen chose. `name` is used for the file."""
        self._name = name
        self.matrix = build_matrix(points, self._units(), one_requirement)
        self.table.clear()
        self.table.setColumnCount(len(self.matrix.columns))
        self.table.setHorizontalHeaderLabels(list(self.matrix.columns))
        self.table.setRowCount(len(self.matrix.rows))
        for row, (point, texts) in enumerate(zip(points, self.matrix.rows, strict=True)):
            for column, text in enumerate(texts[:-1]):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                self.table.setItem(row, column, cell)
            status = coloured_item(point.status, POINT_COLOURS[point.status])
            self.table.setItem(row, len(texts) - 1, status)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.resizeColumnsToContents()
        for column, heading in enumerate(self.matrix.columns):
            widest = _JOINED_WIDTH if heading == JOINED_CONDITIONS else _MAX_WIDTH
            if self.table.columnWidth(column) > widest:
                self.table.setColumnWidth(column, widest)
        self.table.resizeRowsToContents()
        self.export_button.setEnabled(bool(points))
        self.program_button.setEnabled(bool(self._program_points()))

    def _units(self) -> UnitSystem:
        program = self._context.program
        return program.details.unit_system if program else UnitSystem.SI

    def _program_points(self) -> list[Point]:
        program = self._context.program
        return self._context.points.find(program.id) if program else []

    def _export_shown(self) -> None:
        if self.matrix is not None:
            self._save(self.matrix, self._name)

    def _export_program(self) -> None:
        program = self._context.program
        if program is not None:
            matrix = build_matrix(self._program_points(), self._units(), one_requirement=False)
            self._save(matrix, program.details.name)

    def _save(self, matrix: Matrix, name: str) -> None:
        save_document(
            self,
            "Export test matrix",
            f"Test matrix {name}.csv",
            "CSV (*.csv)",
            lambda path: write_table_csv(path, matrix.columns, matrix.rows),
        )
