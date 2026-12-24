"""Requirements screen: submit, review and return requirements (SRS section 3.2).

The tree shows an imported document, its tests, and the test points of each test
(SRS-FTR-013). A typed requirement is one row with its points.
"""

from collections import Counter
from collections.abc import Callable, Sequence
from html import escape
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from ftms.documents.requirement_reader import read_requirements
from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.statuses import RequirementStatus
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.audit import AuditEntry
from ftms.services.conditions import condition_rows, proposal_text, text_conditions
from ftms.services.inputs import PointContent, RequirementInput
from ftms.services.limits import format_speed
from ftms.services.programs import Program
from ftms.services.requirements import Requirement, RequirementGroup, group_by_document
from ftms.services.test_points import Point
from ftms.ui.context import AppContext
from ftms.ui.theme import POINT_COLOURS, STATUS_COLOURS, Colours, badge_html, make_primary
from ftms.ui.views.import_dialog import ImportDialog
from ftms.ui.views.requirement_dialogs import RequirementDialog, ReturnDialog
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.records import (
    NOT_SPECIFIED,
    fields_html,
    history_html,
    range_text,
    text_html,
    warnings_html,
)

_COLUMNS = ["Requirement", "Points", "Status"]
_STATUS = _COLUMNS.index("Status")
_ROW_HEIGHT = 28
_KEY = Qt.ItemDataRole.UserRole

_PROPOSED = "Proposed"  # a point that is created when its test is accepted
_GREY = Colours("#F3F4F6", "#4B5563")

type _Row = RequirementGroup | Requirement | Point | PointContent


class RequirementsView(QWidget):
    point_opened = Signal(int)  # the ID of a test point
    points_opened = Signal(str)  # the number of a requirement, test or document

    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._rows: dict[str, _Row] = {}  # what each row of the tree shows
        self._points: dict[str, list[Point]] = {}  # per requirement number

        self.filter = QComboBox()
        self.filter.addItem("All statuses", None)
        for status in RequirementStatus:
            self.filter.addItem(status.value, status)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.new_button = QPushButton("New requirement…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(QLabel("Status"))
        top.addWidget(self.filter)
        self.import_button = QPushButton("Import PDF…")
        self.import_button.clicked.connect(self._import)
        top.addStretch()
        top.addWidget(self.import_button)
        top.addWidget(self.new_button)

        self.notice = QLabel()
        self.notice.setObjectName("notice")

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(_COLUMNS)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self._show_selected)
        self.tree.itemDoubleClicked.connect(self._double_clicked)

        self.detail = QTextBrowser()
        self.review_button = QPushButton("Start review")
        self.review_button.clicked.connect(self._start_review)
        self.accept_button = QPushButton("Accept")
        self.accept_button.clicked.connect(self._accept)
        self.return_button = QPushButton("Return…")
        self.return_button.clicked.connect(self._return)
        self.edit_button = QPushButton("Edit and resubmit…")
        self.edit_button.clicked.connect(self._edit)
        self.delete_button = QPushButton("Delete…")
        self.delete_button.clicked.connect(self._delete)
        self.points_button = QPushButton("Show in Test points")
        self.points_button.clicked.connect(self._open_points)
        actions = QHBoxLayout()
        actions.addWidget(self.points_button)
        actions.addStretch()
        for button in self._action_buttons():
            actions.addWidget(button)

        detail_panel = QWidget()
        detail_layout = QVBoxLayout(detail_panel)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.addWidget(self.detail)
        detail_layout.addLayout(actions)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.tree)
        splitter.addWidget(detail_panel)
        splitter.setSizes([680, 340])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, stretch=1)

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        expanded = {key for key, item in self._items() if item.isExpanded()}
        selected = self._selected_key()
        self.tree.blockSignals(True)
        self.tree.clear()
        self._rows = {}
        if program:
            self._fill(program)
        for key, item in self._items():
            item.setExpanded(key in expanded)
        for key, item in self._items():
            if key == selected:
                self.tree.setCurrentItem(item)
        self.tree.blockSignals(False)

        if program is None:
            self.notice.setText("Open or create a program on the Program screen first.")
        elif program.archived:
            self.notice.setText("This program is archived. It can only be read.")
        self.notice.setVisible(program is None or program.archived)
        writable = program is not None and not program.archived
        self.new_button.setEnabled(writable)
        self.import_button.setEnabled(writable)
        self._show_selected()

    def _fill(self, program: Program) -> None:
        points: dict[str, list[Point]] = {}
        self._points = points
        for point in self._context.points.find(program.id):
            for number in point.requirement_numbers:
                points.setdefault(number, []).append(point)
        chosen = self.filter.currentData()
        for group in group_by_document(self._context.requirements.find(program.id)):
            tests = [test for test in group.tests if chosen is None or test.status == chosen]
            if not tests:
                continue
            parent: QTreeWidget | QTreeWidgetItem = self.tree
            if group.document:
                count = sum(
                    len(points.get(test.number, ())) or len(test.proposed_points)
                    for test in group.tests
                )
                parent = self._add_row(
                    self.tree,
                    f"document {group.document}",
                    group,
                    [f"{group.number}: {group.document}", str(count)],
                    group.status,
                    STATUS_COLOURS[group.status],
                )
            for test in tests:
                self._add_test(parent, test, points.get(test.number, []))

    def _add_test(
        self, parent: QTreeWidget | QTreeWidgetItem, test: Requirement, points: list[Point]
    ) -> None:
        key = f"test {test.id}"
        count = len(points) or len(test.proposed_points)
        texts = [f"{test.number}: {test.content.title}", str(count or "")]
        row = self._add_row(parent, key, test, texts, test.status, STATUS_COLOURS[test.status])
        for index, proposal in enumerate(test.proposed_points):
            name = f"{_condition_id(proposal)}: {proposal.title}"
            self._add_row(row, f"{key} proposal {index}", proposal, [name], _PROPOSED, _GREY)
        for point in points:
            name = f"{point.number}: {point.content.title}"
            colours = POINT_COLOURS[point.status]
            self._add_row(row, f"{key} point {point.id}", point, [name], point.status, colours)

    def _add_row(
        self,
        parent: QTreeWidget | QTreeWidgetItem,
        key: str,
        shown: _Row,
        texts: list[str],
        status: str,
        colours: Colours,
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, texts)
        item.setData(0, _KEY, key)
        item.setSizeHint(0, QSize(0, _ROW_HEIGHT))
        item.setToolTip(0, texts[0])
        item.setText(_STATUS, status)
        item.setTextAlignment(_STATUS, Qt.AlignmentFlag.AlignCenter)
        item.setBackground(_STATUS, QColor(colours.background))
        item.setForeground(_STATUS, QColor(colours.text))
        self._rows[key] = shown
        return item

    def _items(self) -> list[tuple[str, QTreeWidgetItem]]:
        items = []
        iterator = QTreeWidgetItemIterator(self.tree)
        while item := iterator.value():
            items.append((item.data(0, _KEY), item))
            iterator += 1
        return items

    def _selected_key(self) -> str | None:
        items = self.tree.selectedItems()
        return items[0].data(0, _KEY) if items else None

    def selected_row(self) -> _Row | None:
        key = self._selected_key()
        return None if key is None else self._rows[key]

    def selected(self) -> Requirement | None:
        """The selected test or typed requirement."""
        row = self.selected_row()
        return row if isinstance(row, Requirement) else None

    def _action_buttons(self) -> list[QPushButton]:
        return [
            self.delete_button,
            self.edit_button,
            self.return_button,
            self.review_button,
            self.accept_button,
        ]

    def _show_selected(self) -> None:
        row, program = self.selected_row(), self._context.program
        for button in self._action_buttons():
            button.hide()
        self.points_button.setVisible(self._has_points(row))
        if row is None or program is None:
            self.detail.setPlainText(
                "Select a requirement to see it here. Double-click it to see its tests and points."
            )
            return
        units = program.details.unit_system
        if isinstance(row, Requirement):
            warnings = self._context.requirements.limit_warnings(program.id, row.content)
            history = self._context.requirements.history(row.id)
            self.detail.setHtml(_detail_html(row, warnings, history, units))
            if not program.archived:
                self._show_actions([row], "Start review", "Accept", one_test=True)
        elif isinstance(row, RequirementGroup):
            self.detail.setHtml(_document_html(row))
            if not program.archived:
                self._show_actions(row.tests, "Start review of {} tests", "Accept {} tests")
        else:
            self.detail.setHtml(_point_html(row, units))

    def _has_points(self, row: _Row | None) -> bool:
        if isinstance(row, RequirementGroup):
            return any(self._points.get(test.number) for test in row.tests)
        if isinstance(row, Requirement):
            return bool(self._points.get(row.number))
        return isinstance(row, Point)

    def _double_clicked(self) -> None:
        """A point opens on its own screen; the other rows open or close in the tree."""
        if isinstance(self.selected_row(), Point):
            self._open_points()

    def _open_points(self) -> None:
        row = self.selected_row()
        if isinstance(row, Point):
            self.point_opened.emit(row.id)
        elif isinstance(row, Requirement | RequirementGroup):
            self.points_opened.emit(row.number)

    def _show_actions(
        self, tests: Sequence[Requirement], review: str, accept: str, one_test: bool = False
    ) -> None:
        submitted = [test for test in tests if test.status is RequirementStatus.SUBMITTED]
        reviewing = [test for test in tests if test.status is RequirementStatus.UNDER_REVIEW]
        self.review_button.setText(review.format(len(submitted)))
        self.review_button.setVisible(bool(submitted))
        count = sum(len(test.proposed_points) for test in reviewing)
        create = f" and create {count} points" if count else ""
        self.accept_button.setText(accept.format(len(reviewing)) + create)
        self.accept_button.setVisible(bool(reviewing))
        self.return_button.setVisible(one_test and bool(reviewing))
        status = tests[0].status
        editable = status in (RequirementStatus.SUBMITTED, RequirementStatus.RETURNED)
        returned = status is RequirementStatus.RETURNED
        self.edit_button.setText("Edit and resubmit…" if returned else "Edit…")
        self.edit_button.setVisible(one_test and editable)
        # Only before the review starts (SRS-FTR-016)
        self.delete_button.setVisible(len(submitted) == len(tests))

    def _new(self) -> None:
        program = self._context.program
        if program is None:
            return
        actor = ensure_actor(self._context, self)
        if actor is not None:
            RequirementDialog(self._context, actor, program, parent=self).exec()

    def _import(self) -> None:
        program = self._context.program
        if program is None or not (actor := ensure_actor(self._context, self)):
            return
        name, _ = QFileDialog.getOpenFileName(self, "Import requirements", "", "PDF (*.pdf)")
        if not name:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            document = read_requirements(Path(name))
        except FtmsError as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Import requirements", str(error))
            return
        QApplication.restoreOverrideCursor()
        ImportDialog(self._context, actor, program, document, self).exec()

    def _ready(self) -> tuple[Requirement, Program, Actor] | None:
        requirement, program = self.selected(), self._context.program
        if requirement is None or program is None:
            return None
        actor = ensure_actor(self._context, self)
        return None if actor is None else (requirement, program, actor)

    def _start_review(self) -> None:
        service = self._context.requirements
        self._change(service.start_review, service.start_document_review)

    def _accept(self) -> None:
        service = self._context.requirements
        self._change(service.accept, service.accept_document)

    def _delete(self) -> None:
        row, service = self.selected_row(), self._context.requirements
        if isinstance(row, Requirement):
            what = f"{row.number}: {row.content.title}"
        elif isinstance(row, RequirementGroup):
            what = f"{row.number} and its {len(row.tests)} tests"
        else:
            return
        question = f"Delete {what}? This cannot be undone."
        answer = QMessageBox.question(self, "Delete requirement", question)
        if answer == QMessageBox.StandardButton.Yes:
            self._change(service.delete, service.delete_document)

    def _change(
        self,
        one_test: Callable[[int, Actor], None],
        whole_document: Callable[[int, str, Actor], None],
    ) -> None:
        row, program = self.selected_row(), self._context.program
        if program is None or not (actor := ensure_actor(self._context, self)):
            return
        try:
            if isinstance(row, Requirement):
                one_test(row.id, actor)
            elif isinstance(row, RequirementGroup) and row.document:
                whole_document(program.id, row.document, actor)
        except FtmsError as error:
            QMessageBox.warning(self, "Requirements", str(error))
        self._context.refresh()

    def _return(self) -> None:
        if ready := self._ready():
            requirement, _, actor = ready
            ReturnDialog(self._context, actor, requirement, self).exec()

    def _edit(self) -> None:
        if ready := self._ready():
            requirement, program, actor = ready
            RequirementDialog(self._context, actor, program, requirement, self).exec()


def _condition_id(point: PointContent) -> str:
    return point.condition_ref.rpartition(" / ")[2]


def _document_html(group: RequirementGroup) -> str:
    """The document, and how far its tests are."""
    counts = Counter(test.status for test in group.tests)
    progress = ", ".join(f"{counts[item]} {item}" for item in RequirementStatus if counts[item])
    rows = [
        ("Document", group.document or ""),
        ("Requester", group.tests[0].content.requester),
        ("Tests", f"{len(group.tests)} ({progress})"),
        *((test.number, f"{test.content.title} ({test.reference})") for test in group.tests),
    ]
    badge = badge_html(group.status, STATUS_COLOURS[group.status])
    return f"<h3>{escape(group.number)}</h3><p>{badge}</p>{fields_html(rows)}"


def _point_html(point: Point | PointContent, units: UnitSystem) -> str:
    if isinstance(point, Point):
        title, badge = point.number, badge_html(point.status, POINT_COLOURS[point.status])
        content: PointContent = point.content
        rows = condition_rows(point, units)
    else:
        title, badge = _condition_id(point), badge_html(_PROPOSED, _GREY)
        content = point
        rows = [("Condition", point.condition_ref), *text_conditions(point.test_conditions)]
    return f"<h3>{escape(f'{title}: {content.title}')}</h3><p>{badge}</p>{fields_html(rows)}"


def _detail_html(
    requirement: Requirement,
    warnings: list[str],
    history: list[AuditEntry],
    units: UnitSystem,
) -> str:
    content = requirement.content
    parts = [f"<h3>{requirement.number}: {escape(content.title)}</h3>"]
    parts.append(f"<p>{badge_html(requirement.status, STATUS_COLOURS[requirement.status])}</p>")
    if requirement.return_reason:
        parts.append(f"<p><b>Returned because:</b> {text_html(requirement.return_reason)}</p>")
    parts.append(warnings_html(warnings))
    parts.append(fields_html(_detail_rows(requirement, content, units)))
    parts.append(history_html(history))
    return "".join(parts)


def _detail_rows(
    requirement: Requirement, content: RequirementInput, units: UnitSystem
) -> list[tuple[str, str]]:
    def altitude(value: float) -> str:
        return format_quantity(value, Quantity.ALTITUDE, units)

    def speed(value: float) -> str:
        return format_speed(value, content.speed_type)

    weight, cg = content.weight_kg, content.cg_pct_mac
    return [
        ("Requester", content.requester),
        ("Discipline", content.discipline),
        ("Priority", content.priority),
        ("Objective", content.objective),
        ("Parameters", content.parameters),
        ("Altitude", range_text(content.alt_min_m, content.alt_max_m, altitude)),
        ("Speed", range_text(content.speed_min, content.speed_max, speed)),
        (
            "Weight",
            NOT_SPECIFIED if weight is None else format_quantity(weight, Quantity.WEIGHT, units),
        ),
        ("CG", NOT_SPECIFIED if cg is None else f"{cg:g} % MAC"),
        ("Configuration", requirement.configuration_name or NOT_SPECIFIED),
        ("Success criteria", content.success_criteria),
        ("Certification", content.cert_reference or "None"),
        *(
            (name, text)
            for name, text in (
                ("Test procedure", content.procedure),
                ("Prerequisites", content.prerequisites),
                ("Source", requirement.source),
                ("Proposed points", _proposed_text(requirement, units)),
            )
            if text
        ),
    ]


def _proposed_text(requirement: Requirement, units: UnitSystem) -> str:
    """The points that are created when the requirement is accepted (SRS-FTR-012)."""
    return "\n".join(
        f"{point.condition_ref}: {point.title}. {proposal_text(point, units)}"
        for point in requirement.proposed_points
    )
