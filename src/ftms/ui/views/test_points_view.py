"""Test points screen: table, envelope plot and details (SRS section 3.3)."""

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
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.statuses import TestPointStatus
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.limits import format_speed
from ftms.services.programs import Program
from ftms.services.test_points import Point
from ftms.ui.context import AppContext
from ftms.ui.theme import POINT_COLOURS, badge_html, coloured_item, make_primary
from ftms.ui.views.test_point_dialogs import GridDialog, PointDialog
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.envelope_plot import EnvelopePlot
from ftms.ui.widgets.records import (
    NOT_SPECIFIED,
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
        self.grid_button = QPushButton("New grid…")
        self.grid_button.clicked.connect(self._new_grid)
        self.new_button = QPushButton("New test point…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(QLabel("Status"))
        top.addWidget(self.filter)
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
        actions = QHBoxLayout()
        actions.addStretch()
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
        layout.addWidget(splitter, stretch=1)

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        selected = self.selected()
        self._points = (
            self._context.points.find(program.id, self.filter.currentData()) if program else []
        )
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._points))
        for row, point in enumerate(self._points):
            units = program.details.unit_system if program else UnitSystem.SI
            altitude, speed = _altitude(point, units), _speed(point)
            texts = [point.number, point.content.title, altitude or "", speed or ""]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(text))
            badge = coloured_item(point.status, POINT_COLOURS[point.status])
            self.table.setItem(row, len(texts), badge)
            if selected is not None and point.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)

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
        names = {item.code: item.name for item in self._context.library.techniques()}
        weight = content.weight_kg
        weight_text = None if weight is None else format_quantity(weight, Quantity.WEIGHT, units)
        cg_text = None if content.cg_pct_mac is None else f"{content.cg_pct_mac:g} % MAC"
        return [
            ("Requirements", ", ".join(point.requirement_numbers)),
            ("Technique", names.get(content.technique_code, content.technique_code)),
            ("Altitude", _altitude(point, units) or NOT_SPECIFIED),
            ("Speed", _speed(point) or NOT_SPECIFIED),
            ("Weight", _with_label(weight_text, content.weight_label)),
            ("CG", _with_label(cg_text, content.cg_label)),
            ("Configuration", point.configuration_name or NOT_SPECIFIED),
            ("Good runs required", str(content.runs_required)),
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


def _altitude(point: Point, units: UnitSystem) -> str | None:
    value = point.content.alt_m
    return None if value is None else format_quantity(value, Quantity.ALTITUDE, units)


def _speed(point: Point) -> str | None:
    value = point.content.speed
    return None if value is None else format_speed(value, point.content.speed_type)


def _with_label(value: str | None, label: str | None) -> str:
    if value and label:
        return f"{value} ({label})"
    return value or label or NOT_SPECIFIED
