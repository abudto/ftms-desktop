"""Requirements screen: submit, review and return requirements (SRS section 3.2)."""

from collections.abc import Callable
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.requirements import SpeedType
from ftms.domain.statuses import RequirementStatus
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.audit import AuditEntry, format_utc
from ftms.services.inputs import RequirementInput
from ftms.services.programs import Program
from ftms.services.requirements import Requirement
from ftms.ui.context import AppContext
from ftms.ui.theme import STATUS_COLOURS, badge_html, coloured_item, make_primary
from ftms.ui.views.requirement_dialogs import RequirementDialog, ReturnDialog
from ftms.ui.widgets.actor_dialog import ensure_actor

_NOT_SPECIFIED = "Not specified"
_COLUMNS = ["ID", "Title", "Discipline", "Priority", "Status"]


class RequirementsView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._requirements: list[Requirement] = []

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
        top.addStretch()
        top.addWidget(self.new_button)

        self.notice = QLabel()
        self.notice.setObjectName("notice")

        self.table = QTableWidget(0, len(_COLUMNS))
        self.table.setHorizontalHeaderLabels(_COLUMNS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._show_selected)

        self.detail = QTextBrowser()
        self.review_button = QPushButton("Start review")
        self.review_button.clicked.connect(self._start_review)
        self.accept_button = QPushButton("Accept")
        self.accept_button.clicked.connect(self._accept)
        self.return_button = QPushButton("Return…")
        self.return_button.clicked.connect(self._return)
        self.edit_button = QPushButton("Edit and resubmit…")
        self.edit_button.clicked.connect(self._edit)
        actions = QHBoxLayout()
        actions.addStretch()
        for button in self._action_buttons():
            actions.addWidget(button)

        detail_panel = QWidget()
        detail_layout = QVBoxLayout(detail_panel)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.addWidget(self.detail)
        detail_layout.addLayout(actions)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(detail_panel)
        splitter.setSizes([560, 440])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, stretch=1)

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        selected = self.selected()
        self._requirements = (
            self._context.requirements.find(program.id, self.filter.currentData())
            if program
            else []
        )
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._requirements))
        for row, item in enumerate(self._requirements):
            content = item.content
            texts = [item.number, content.title, content.discipline, content.priority]
            for column, text in enumerate(texts):
                self.table.setItem(row, column, QTableWidgetItem(str(text)))
            badge = coloured_item(item.status, STATUS_COLOURS[item.status])
            self.table.setItem(row, len(texts), badge)
            if selected is not None and item.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)

        if program is None:
            self.notice.setText("Open or create a program on the Program screen first.")
        elif program.archived:
            self.notice.setText("This program is archived. It can only be read.")
        self.notice.setVisible(program is None or program.archived)
        self.new_button.setEnabled(program is not None and not program.archived)
        self._show_selected()

    def selected(self) -> Requirement | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._requirements):
            return None
        return self._requirements[rows[0].row()]

    def _action_buttons(self) -> list[QPushButton]:
        return [self.review_button, self.accept_button, self.return_button, self.edit_button]

    def _show_selected(self) -> None:
        requirement, program = self.selected(), self._context.program
        for button in self._action_buttons():
            button.hide()
        if requirement is None or program is None:
            self.detail.setPlainText("Select a requirement to see it here.")
            return
        warnings = self._context.requirements.limit_warnings(program.id, requirement.content)
        history = self._context.requirements.history(requirement.id)
        self.detail.setHtml(
            _detail_html(requirement, warnings, history, program.details.unit_system)
        )
        if program.archived:
            return
        reviewing = requirement.status is RequirementStatus.UNDER_REVIEW
        self.review_button.setVisible(requirement.status is RequirementStatus.SUBMITTED)
        self.accept_button.setVisible(reviewing)
        self.return_button.setVisible(reviewing)
        self.edit_button.setVisible(requirement.status is RequirementStatus.RETURNED)

    def _new(self) -> None:
        program = self._context.program
        if program is None:
            return
        actor = ensure_actor(self._context, self)
        if actor is not None:
            RequirementDialog(self._context, actor, program, parent=self).exec()

    def _ready(self) -> tuple[Requirement, Program, Actor] | None:
        requirement, program = self.selected(), self._context.program
        if requirement is None or program is None:
            return None
        actor = ensure_actor(self._context, self)
        return None if actor is None else (requirement, program, actor)

    def _change(self, action: Callable[[int, Actor], None]) -> None:
        if ready := self._ready():
            requirement, _, actor = ready
            try:
                action(requirement.id, actor)
            except FtmsError as error:
                QMessageBox.warning(self, requirement.number, str(error))
            self._context.refresh()

    def _start_review(self) -> None:
        self._change(self._context.requirements.start_review)

    def _accept(self) -> None:
        self._change(self._context.requirements.accept)

    def _return(self) -> None:
        if ready := self._ready():
            requirement, _, actor = ready
            ReturnDialog(self._context, actor, requirement, self).exec()

    def _edit(self) -> None:
        if ready := self._ready():
            requirement, program, actor = ready
            RequirementDialog(self._context, actor, program, requirement, self).exec()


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
        parts.append(f"<p><b>Returned because:</b> {_text(requirement.return_reason)}</p>")
    for warning in warnings:
        parts.append(f"<p><b>Warning:</b> {escape(warning)}</p>")
    parts.append("<table cellpadding='3'>")
    for label, value in _detail_rows(requirement, content, units):
        parts.append(f"<tr><td><b>{label}</b></td><td>{_text(value)}</td></tr>")
    parts.append("</table><p><b>History</b></p>")
    for entry in history:
        line = f"{format_utc(entry.timestamp)}  {entry.new_value}"
        line += f", by {entry.user_name} ({entry.user_role})"
        if entry.comment:
            line += f": {entry.comment}"
        parts.append(f"<p>{_text(line)}</p>")
    return "".join(parts)


def _detail_rows(
    requirement: Requirement, content: RequirementInput, units: UnitSystem
) -> list[tuple[str, str]]:
    def altitude(value: float) -> str:
        return format_quantity(value, Quantity.ALTITUDE, units)

    def speed(value: float) -> str:
        is_mach = content.speed_type is SpeedType.MACH
        return f"Mach {value:g}" if is_mach else f"{value:g} KCAS"

    weight, cg = content.weight_kg, content.cg_pct_mac
    return [
        ("Requester", content.requester),
        ("Discipline", content.discipline),
        ("Priority", content.priority),
        ("Objective", content.objective),
        ("Parameters", content.parameters),
        ("Altitude", _range(content.alt_min_m, content.alt_max_m, altitude)),
        ("Speed", _range(content.speed_min, content.speed_max, speed)),
        (
            "Weight",
            _NOT_SPECIFIED if weight is None else format_quantity(weight, Quantity.WEIGHT, units),
        ),
        ("CG", _NOT_SPECIFIED if cg is None else f"{cg:g} % MAC"),
        ("Configuration", requirement.configuration_name or _NOT_SPECIFIED),
        ("Success criteria", content.success_criteria),
        ("Certification", content.cert_reference or "None"),
    ]


def _range(low: float | None, high: float | None, show: Callable[[float], str]) -> str:
    if low is not None and high is not None:
        return show(low) if low == high else f"{show(low)} to {show(high)}"
    if low is not None:
        return f"{show(low)} or more"
    if high is not None:
        return f"Up to {show(high)}"
    return _NOT_SPECIFIED


def _text(value: str) -> str:
    return escape(value).replace("\n", "<br>")
