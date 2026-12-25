"""Hazard analysis screen: write, submit, approve and revise analyses (SRS section 3.4)."""

from collections.abc import Callable
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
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

from ftms.documents.ftha_pdf import write_ftha_pdf
from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.domain.risk import RiskLevel
from ftms.domain.statuses import FthaStatus
from ftms.domain.units import UnitSystem
from ftms.services.audit import format_utc
from ftms.services.conditions import conditions_line
from ftms.services.hazards import Ftha, Hazard
from ftms.services.programs import Program
from ftms.ui.context import AppContext
from ftms.ui.theme import FTHA_COLOURS, RISK_COLOURS, badge_html, coloured_item, make_primary
from ftms.ui.views.hazard_dialogs import (
    FthaDialog,
    HazardDialog,
    RejectDialog,
    SuggestionsDialog,
    risk_text,
)
from ftms.ui.views.program_dialogs import RiskMatrixDialog
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.export import save_document
from ftms.ui.widgets.records import NOT_SPECIFIED, fields_html, history_html, record_table

_COLUMNS = ["ID", "Rev", "Title", "Risk", "Status"]
_HAZARD_COLUMNS = ["Hazard", "Before", "After"]


class HazardView(QWidget):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._fthas: list[Ftha] = []

        self.show_old = QCheckBox("Show earlier revisions")
        self.show_old.toggled.connect(self.refresh)
        self.new_button = QPushButton("New hazard analysis…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(self.show_old)
        self.matrix_button = _button("Risk matrix…", self._show_matrix)
        top.addStretch()
        top.addWidget(self.matrix_button)
        top.addWidget(self.new_button)
        self.notice = QLabel()
        self.notice.setObjectName("notice")

        self.table = record_table(_COLUMNS, stretch=2)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.hazards = record_table(_HAZARD_COLUMNS, stretch=0)
        self.hazards.itemSelectionChanged.connect(self._show_detail)
        self.suggest_button = _button("Suggested hazards…", self._suggest)
        self.add_button = _button("Add hazard…", self._add_hazard)
        self.edit_hazard_button = _button("Edit hazard…", self._edit_hazard)
        self.remove_button = _button("Remove", self._remove_hazard)
        self.detail = QTextBrowser()
        self.edit_button = _button("Edit…", self._edit)
        self.submit_button = _button("Submit", self._submit)
        self.approve_button = _button("Approve", self._approve)
        self.reject_button = _button("Reject…", self._reject)
        self.reopen_button = _button("Back to draft", self._reopen)
        self.revise_button = _button("New revision…", self._revise)
        self.pdf_button = _button("PDF…", self._export)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.table)
        left_layout.addWidget(self.hazards)
        left_layout.addLayout(_row_of_buttons(self._hazard_buttons()))
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.detail)
        right_layout.addLayout(_row_of_buttons(self._ftha_buttons()))
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([540, 460])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, stretch=1)
        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program, selected = self._context.program, self.selected()
        self._fthas = (
            self._context.hazards.find(program.id, self.show_old.isChecked()) if program else []
        )
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._fthas))
        for row, ftha in enumerate(self._fthas):
            title = ftha.title if ftha.is_current else f"{ftha.title} (replaced)"
            for column, text in enumerate([ftha.number, str(ftha.revision), title]):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.table.setItem(row, 3, _risk_item(ftha.overall_risk))
            self.table.setItem(row, 4, coloured_item(ftha.status, FTHA_COLOURS[ftha.status]))
            if selected is not None and ftha.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        writable = program is not None and not program.archived
        if program is None:
            self.notice.setText("Open or create a program on the Program screen first.")
        else:
            self.notice.setText("This program is archived. It can only be read.")
        self.notice.setVisible(not writable)
        self.new_button.setEnabled(writable)
        self.matrix_button.setEnabled(program is not None)
        self._show_selected()

    def selected(self) -> Ftha | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._fthas):
            return None
        return self._fthas[rows[0].row()]

    def selected_hazard(self) -> Hazard | None:
        ftha, rows = self.selected(), self.hazards.selectionModel().selectedRows()
        if ftha is None or not rows or rows[0].row() >= len(ftha.hazards):
            return None
        return ftha.hazards[rows[0].row()]

    def _hazard_buttons(self) -> list[QPushButton]:
        return [self.suggest_button, self.add_button, self.edit_hazard_button, self.remove_button]

    def _ftha_buttons(self) -> list[QPushButton]:
        return [
            self.pdf_button,
            self.edit_button,
            self.reject_button,
            self.reopen_button,
            self.revise_button,
            self.submit_button,
            self.approve_button,
        ]

    def _show_selected(self) -> None:
        ftha, program = self.selected(), self._context.program
        hazards = ftha.hazards if ftha else ()
        self.hazards.blockSignals(True)
        self.hazards.clearSelection()
        self.hazards.setRowCount(len(hazards))
        for row, hazard in enumerate(hazards):
            self.hazards.setItem(row, 0, QTableWidgetItem(hazard.content.description))
            self.hazards.setItem(row, 1, _risk_item(hazard.risk_before))
            self.hazards.setItem(row, 2, _risk_item(hazard.risk_after))
        self.hazards.blockSignals(False)

        status = ftha.status if ftha and program and not program.archived else None
        draft = status is FthaStatus.DRAFT
        for button in (*self._hazard_buttons(), self.edit_button, self.submit_button):
            button.setVisible(draft)
        self.approve_button.setVisible(status is FthaStatus.SUBMITTED)
        self.reject_button.setVisible(status is FthaStatus.SUBMITTED)
        self.reopen_button.setVisible(status is FthaStatus.REJECTED)
        current = ftha is not None and ftha.is_current
        self.revise_button.setVisible(status is FthaStatus.APPROVED and current)
        self.pdf_button.setVisible(ftha is not None)
        self._show_detail()

    def _show_detail(self) -> None:
        ftha, program, hazard = self.selected(), self._context.program, self.selected_hazard()
        self.edit_hazard_button.setEnabled(hazard is not None)
        self.remove_button.setEnabled(hazard is not None)
        if ftha is None or program is None:
            self.detail.setPlainText("Select a hazard analysis to see it here.")
            return
        if hazard is not None:
            self.detail.setHtml(_hazard_html(hazard))
            return
        history = self._context.hazards.history(ftha.id)
        self.detail.setHtml(_ftha_html(ftha, program.details.unit_system) + history_html(history))

    def _new(self) -> None:
        program = self._context.program
        if program is not None and (actor := ensure_actor(self._context, self)):
            FthaDialog(self._context, actor, program, parent=self).exec()

    def _show_matrix(self) -> None:
        program = self._context.program
        if program is None:
            return
        actor = None if program.archived else ensure_actor(self._context, self)
        RiskMatrixDialog(self._context, actor, program, self).exec()

    def _ready(self) -> tuple[Ftha, Program, Actor] | None:
        ftha, program = self.selected(), self._context.program
        if ftha is None or program is None:
            return None
        actor = ensure_actor(self._context, self)
        return None if actor is None else (ftha, program, actor)

    def _change(self, action: Callable[[int, Actor], object]) -> None:
        if ready := self._ready():
            ftha, _, actor = ready
            try:
                action(ftha.id, actor)
            except FtmsError as error:
                QMessageBox.warning(self, ftha.label, str(error))
            self._context.refresh()

    def _edit(self) -> None:
        if ready := self._ready():
            ftha, program, actor = ready
            FthaDialog(self._context, actor, program, ftha, self).exec()

    def _submit(self) -> None:
        self._change(self._context.hazards.submit)

    def _approve(self) -> None:
        self._change(self._context.hazards.approve)

    def _reopen(self) -> None:
        self._change(self._context.hazards.reopen)

    def _reject(self) -> None:
        if ready := self._ready():
            ftha, _, actor = ready
            RejectDialog(self._context, actor, ftha, self).exec()

    def _revise(self) -> None:
        question = (
            "Start a new revision? Its test points go back to Planned until the new revision is "
            "approved. The approved revision stays stored."
        )
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(self, "New revision", question) == yes:
            self._change(self._context.hazards.revise)

    def _export(self) -> None:
        ftha, program = self.selected(), self._context.program
        if ftha is not None and program is not None:
            save_document(
                self,
                f"Hazard analysis PDF, {ftha.label}",
                f"{ftha.label}.pdf",
                "PDF (*.pdf)",
                lambda path: write_ftha_pdf(path, program, ftha, "A4"),
            )

    def _suggest(self) -> None:
        if ready := self._ready():
            ftha, _, actor = ready
            SuggestionsDialog(self._context, actor, ftha, self).exec()

    def _add_hazard(self) -> None:
        if ready := self._ready():
            ftha, program, actor = ready
            HazardDialog(self._context, actor, program, ftha, parent=self).exec()

    def _edit_hazard(self) -> None:
        hazard = self.selected_hazard()
        if hazard is not None and (ready := self._ready()):
            ftha, program, actor = ready
            HazardDialog(self._context, actor, program, ftha, hazard, self).exec()

    def _remove_hazard(self) -> None:
        hazard = self.selected_hazard()
        if hazard is None:
            return
        question = f"Remove this hazard from the draft?\n\n{hazard.content.description}"
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(self, "Remove hazard", question) == yes:
            self._change(lambda _, actor: self._context.hazards.remove_hazard(hazard.id, actor))


def _button(text: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton(text)
    button.clicked.connect(lambda: action())
    return button


def _row_of_buttons(buttons: list[QPushButton]) -> QHBoxLayout:
    row = QHBoxLayout()
    row.addStretch()
    for button in buttons:
        row.addWidget(button)
    return row


def _risk_item(level: RiskLevel | None) -> QTableWidgetItem:
    if level is None:
        return QTableWidgetItem(risk_text(None))
    return coloured_item(risk_text(level), RISK_COLOURS[level])


def _ftha_html(ftha: Ftha, units: UnitSystem) -> str:
    approved = f"{ftha.approver}, {format_utc(ftha.approved_at)}" if ftha.approved_at else "No"
    rows = [
        ("Techniques", ", ".join(ftha.techniques) or NOT_SPECIFIED),
        ("Overall risk", risk_text(ftha.overall_risk)),
        ("Author", ftha.author),
        ("Approved by", approved),
    ]
    if ftha.rejection_reason and ftha.status is not FthaStatus.APPROVED:
        rows.append(("Last rejected because", ftha.rejection_reason))
    rows += [
        (point.number, f"{point.content.title}, {conditions_line(point, units)}")
        for point in ftha.points
    ]
    replaced = "" if ftha.is_current else "<p><b>Replaced by a newer revision.</b></p>"
    return (
        f"<h3>{ftha.label}: {escape(ftha.title)}</h3>"
        f"<p>{badge_html(ftha.status, FTHA_COLOURS[ftha.status])}</p>{replaced}{fields_html(rows)}"
    )


def _hazard_html(hazard: Hazard) -> str:
    content = hazard.content
    source = "Added in this analysis"
    if hazard.library_hazard_id is not None:
        source = f"HL-{hazard.library_hazard_id:04d}, version {hazard.library_version}"
    rows = [
        ("Causes", content.causes or NOT_SPECIFIED),
        ("Effects", content.effects or NOT_SPECIFIED),
        ("Risk before", risk_text(hazard.risk_before)),
        ("Mitigations", content.mitigations or NOT_SPECIFIED),
        ("Minimizing procedures", content.minimizing_procedures or NOT_SPECIFIED),
        ("Emergency procedures", content.emergency_procedures or NOT_SPECIFIED),
        ("Risk after", risk_text(hazard.risk_after)),
        ("Source", source),
    ]
    return f"<h3>{escape(content.description)}</h3>{fields_html(rows)}"
