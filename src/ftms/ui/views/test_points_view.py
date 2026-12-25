"""Test points screen: table, envelope plot, details and test matrix (SRS section 3.3)."""

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.statuses import TestPointStatus
from ftms.domain.units import UnitSystem
from ftms.services.conditions import NOT_SPECIFIED, altitude_text, condition_rows, speed_text
from ftms.services.programs import Program
from ftms.services.requirements import group_by_document
from ftms.services.test_points import Point
from ftms.ui.context import AppContext
from ftms.ui.theme import POINT_COLOURS, badge_html, coloured_item, make_primary
from ftms.ui.views.test_matrix_tab import MatrixTab
from ftms.ui.views.test_point_dialogs import GridDialog, PointDialog, PrerequisitesDialog
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.envelope_plot import EnvelopePlot
from ftms.ui.widgets.records import (
    fields_html,
    history_html,
    record_table,
    warnings_html,
)

_COLUMNS = ["ID", "Title", "Altitude", "Speed", "Status"]


class PointsView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._points: list[Point] = []

        self.filter = QComboBox()
        self.filter.addItem("All statuses", None)
        for status in TestPointStatus:
            self.filter.addItem(status.value, status)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.requirement = QComboBox()
        self.requirement.setMinimumWidth(320)
        self.requirement.currentIndexChanged.connect(self.refresh)
        self.grid_button = QPushButton("New grid…")
        self.grid_button.clicked.connect(self._new_grid)
        self.new_button = QPushButton("New test point…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(QLabel("Status"))
        top.addWidget(self.filter)
        top.addWidget(QLabel("Requirement"))
        top.addWidget(self.requirement)
        top.addStretch()
        top.addWidget(self.grid_button)
        top.addWidget(self.new_button)

        self.notice = QLabel()
        self.notice.setObjectName("notice")

        self.table = record_table(_COLUMNS, stretch=1)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.plot = EnvelopePlot()
        self.plot.point_clicked.connect(self._select)
        upper = QSplitter(Qt.Orientation.Horizontal)
        upper.addWidget(self.table)
        upper.addWidget(self.plot)
        upper.setSizes([520, 480])

        self.detail = QTextBrowser()
        self.delete_button = QPushButton("Delete…")
        self.delete_button.clicked.connect(self._delete)
        self.edit_button = QPushButton("Edit…")
        self.edit_button.clicked.connect(self._edit)
        self.prerequisites_button = QPushButton("Prerequisites…")
        self.prerequisites_button.clicked.connect(self._edit_prerequisites)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.prerequisites_button)
        actions.addWidget(self.delete_button)
        actions.addWidget(self.edit_button)
        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.addWidget(self.detail)
        lower_layout.addLayout(actions)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(upper)
        splitter.addWidget(lower)
        splitter.setSizes([370, 230])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        self.matrix = MatrixTab(context)
        self.tabs = QTabWidget()
        self.tabs.addTab(splitter, "Points and envelope")
        self.tabs.addTab(self.matrix, "Test matrix")
        layout.addWidget(self.tabs, stretch=1)

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        selected = self.selected()
        every_point = self._context.points.find(program.id) if program else []
        numbers = self._offer_requirements(every_point)
        status = self.filter.currentData()
        self._points = [
            point
            for point in every_point
            if (status is None or point.status == status)
            and (numbers is None or not numbers.isdisjoint(point.requirement_numbers))
        ]
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._points))
        for row, point in enumerate(self._points):
            units = program.details.unit_system if program else UnitSystem.SI
            altitude, speed = altitude_text(point, units), speed_text(point)
            texts = [point.number, point.content.title, altitude or "", speed or ""]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
            badge = coloured_item(point.status, POINT_COLOURS[point.status])
            self.table.setItem(row, len(texts), badge)
            if selected is not None and point.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)

        name = self.requirement.currentData() or (program.details.name if program else "")
        one_requirement = numbers is not None and len(numbers) == 1
        self.matrix.show_points(self._points, name, one_requirement)
        self.plot.setVisible(program is not None)
        if program is None:
            self.notice.setText("Open or create a program on the Program screen first.")
        else:
            limits = self._context.programs.limits(program.id)
            self.plot.show_points(self._points, limits, program.details.unit_system)
            if program.archived:
                self.notice.setText("This program is archived. It can only be read.")
        writable = program is not None and not program.archived
        self.notice.setVisible(not writable)
        self.new_button.setEnabled(writable)
        self.grid_button.setEnabled(writable)
        self._show_selected()

    def _offer_requirements(self, points: list[Point]) -> set[str] | None:
        """List the requirements that have points, and return the numbers of the chosen one."""
        program, current = self._context.program, self.requirement.currentData()
        used = {number for point in points for number in point.requirement_numbers}
        requirements = self._context.requirements.find(program.id) if program else []
        offered: dict[str, set[str]] = {}
        self.requirement.blockSignals(True)
        self.requirement.clear()
        self.requirement.addItem("All requirements", None)
        for group in group_by_document(item for item in requirements if item.number in used):
            if group.document:
                offered[group.number] = {item.number for item in group.tests}
                self.requirement.addItem(f"{group.number}, all tests", group.number)
            for item in group.tests:
                offered[item.number] = {item.number}
                self.requirement.addItem(f"{item.number}: {item.content.title}", item.number)
        found = self.requirement.findData(current) if current is not None else 0
        self.requirement.setCurrentIndex(max(found, 0))
        self.requirement.blockSignals(False)
        return offered.get(self.requirement.currentData())

    def show_requirement(self, number: str) -> None:
        """Show the points of a requirement, test or document, in every status (SRS-TP-013)."""
        self.filter.setCurrentIndex(0)
        self.requirement.setCurrentIndex(max(self.requirement.findData(number), 0))

    def show_point(self, point_id: int) -> None:
        self.filter.setCurrentIndex(0)
        self.requirement.setCurrentIndex(0)
        self.tabs.setCurrentIndex(0)
        self._select(point_id)
        self.table.scrollTo(self.table.currentIndex())

    def selected(self) -> Point | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._points):
            return None
        return self._points[rows[0].row()]

    def _select(self, point_id: int) -> None:
        for row, point in enumerate(self._points):
            if point.id == point_id:
                self.table.selectRow(row)

    def _show_selected(self) -> None:
        point, program = self.selected(), self._context.program
        self.plot.highlight(point.id if point else None)
        writable = point is not None and program is not None and not program.archived
        self.edit_button.setVisible(writable)
        self.prerequisites_button.setVisible(writable)
        self.delete_button.setVisible(writable and point is not None and not point.locked)
        if point is None or program is None:
            self.detail.setPlainText("Select a test point to see it here.")
            return
        [warnings] = self._context.points.limit_warnings(program.id, [point.content])
        self.detail.setHtml(
            f"<h3>{point.number}: {escape(point.content.title)}</h3>"
            f"<p>{badge_html(point.status, POINT_COLOURS[point.status])}</p>"
            + warnings_html(warnings)
            + fields_html(self._fields(point, program.details.unit_system))
            + history_html(self._context.points.history(point.id))
        )

    def _fields(self, point: Point, units: UnitSystem) -> list[tuple[str, str]]:
        content = point.content
        names = {item.code: item.name for item in self._context.points.techniques()}
        needed = [item.number for item in self._context.flights.prerequisites(point.id)]
        return [
            ("Requirements", ", ".join(point.requirement_numbers)),
            ("Technique", names.get(content.technique_code) or NOT_SPECIFIED),
            *condition_rows(point, units),
            ("Good runs required", str(content.runs_required)),
            ("Needs first", ", ".join(needed) or "None"),
            ("Data requirements", content.data_requirements or "None"),
            ("Notes", content.notes or "None"),
        ]

    def _new(self) -> None:
        program = self._context.program
        if program is not None and (actor := ensure_actor(self._context, self)):
            PointDialog(self._context, actor, program, parent=self).exec()

    def _new_grid(self) -> None:
        program = self._context.program
        if program is not None and (actor := ensure_actor(self._context, self)):
            GridDialog(self._context, actor, program, self).exec()

    def _ready(self) -> tuple[Point, Program, Actor] | None:
        point, program = self.selected(), self._context.program
        if point is None or program is None:
            return None
        actor = ensure_actor(self._context, self)
        return None if actor is None else (point, program, actor)

    def _edit(self) -> None:
        if ready := self._ready():
            point, program, actor = ready
            PointDialog(self._context, actor, program, point, self).exec()

    def _edit_prerequisites(self) -> None:
        if ready := self._ready():
            point, program, actor = ready
            PrerequisitesDialog(self._context, actor, program, point, self).exec()

    def _delete(self) -> None:
        if ready := self._ready():
            point, _, actor = ready
            question = f"Delete {point.number}: {point.content.title}? This cannot be undone."
            if QMessageBox.question(self, "Delete test point", question) != (
                QMessageBox.StandardButton.Yes
            ):
                return
            try:
                self._context.points.delete(point.id, actor)
            except FtmsError as error:
                QMessageBox.warning(self, point.number, str(error))
            self._context.refresh()
