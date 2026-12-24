"""Forms of the Hazard analysis screen."""

from collections.abc import Iterable
from enum import Enum

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QTableWidgetItem,
    QWidget,
)

from ftms.domain.errors import ValidationError
from ftms.domain.people import Actor
from ftms.domain.risk import Probability, RiskLevel, Severity
from ftms.services.hazards import DISCLAIMER, Ftha, Hazard
from ftms.services.inputs import FthaInput, HazardInput, build
from ftms.services.programs import Program
from ftms.ui.context import AppContext
from ftms.ui.views.program_dialogs import probability_label, severity_label
from ftms.ui.widgets.forms import FormDialog, row_of, text_area
from ftms.ui.widgets.records import record_table


class FthaDialog(FormDialog):
    """Creates a hazard analysis, or changes the heading and points of a draft."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        ftha: Ftha | None = None,
        parent: QWidget | None = None,
    ) -> None:
        title = f"Edit {ftha.label}" if ftha else "New hazard analysis"
        super().__init__(title, "Save", parent)
        self._context, self._actor, self._program, self._ftha = context, actor, program, ftha
        self.title = QLineEdit(ftha.title if ftha else "")
        self.technique = QComboBox()
        self._points = context.hazards.available_points(program.id, ftha.id if ftha else None)
        codes = {point.content.technique_code for point in self._points}
        for technique in context.library.techniques():
            if technique.code in codes or (ftha and technique.code == ftha.technique_code):
                self.technique.addItem(f"{technique.name} ({technique.code})", technique.code)
        if ftha:
            self.technique.setCurrentIndex(self.technique.findData(ftha.technique_code))
            self.technique.setEnabled(False)
        self.points = QListWidget()
        self.points.setFixedHeight(180)
        self.raised = QComboBox()
        self.raised.addItem("Highest risk of the hazards", None)
        for level in RiskLevel:
            self.raised.addItem(f"At least {level.name.capitalize()}", level)
        if ftha and ftha.raised_risk:
            self.raised.setCurrentIndex(self.raised.findData(ftha.raised_risk))
        self.form.addRow("Title", self.title)
        self.form.addRow("Technique", self.technique)
        self.form.addRow("Test points", self.points)
        self.form.addRow("Overall risk", self.raised)
        self.technique.currentIndexChanged.connect(self._list_points)
        self._list_points()
        if not self._points:
            self.show_message("There are no planned test points without a hazard analysis.")
        self.resize(560, 440)

    def _list_points(self) -> None:
        covered = {point.id for point in self._ftha.points} if self._ftha else set()
        self.points.clear()
        for point in self._points:
            if point.content.technique_code != self.technique.currentData():
                continue
            entry = QListWidgetItem(f"{point.number}: {point.content.title}")
            entry.setData(Qt.ItemDataRole.UserRole, point.id)
            entry.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checked = point.id in covered
            entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.points.addItem(entry)

    def save(self) -> bool:
        entries = [self.points.item(row) for row in range(self.points.count())]
        content = build(
            FthaInput,
            title=self.title.text(),
            point_ids=tuple(
                entry.data(Qt.ItemDataRole.UserRole)
                for entry in entries
                if entry.checkState() is Qt.CheckState.Checked
            ),
            raised_risk=self.raised.currentData(),
        )
        if self._ftha is None:
            self._context.hazards.create(self._program.id, content, self._actor)
        else:
            self._context.hazards.update(self._ftha.id, content, self._actor)
        self._context.refresh()
        return True


class HazardDialog(FormDialog):
    """Adds a hazard to a draft, or edits one."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        ftha: Ftha,
        hazard: Hazard | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Edit hazard" if hazard else "New hazard", "Save", parent)
        self._context, self._actor, self._ftha, self._hazard = context, actor, ftha, hazard
        self._matrix = context.programs.risk_matrix(program.id)
        old = hazard.content if hazard else None
        self.description = QLineEdit(old.description if old else "")
        self.causes = text_area(old.causes if old else "")
        self.effects = text_area(old.effects if old else "")
        self.mitigations = text_area(old.mitigations if old else "")
        self.minimizing = text_area(old.minimizing_procedures if old else "")
        self.emergency = text_area(old.emergency_procedures if old else "")
        self.severity_before = _severities(old.severity_before if old else None)
        self.probability_before = _probabilities(old.probability_before if old else None)
        self.severity_after = _severities(old.severity_after if old else None)
        self.probability_after = _probabilities(old.probability_after if old else None)
        self.risk_before, self.risk_after = QLabel(), QLabel()

        self.form.addRow("Hazard", self.description)
        self.form.addRow("Causes", self.causes)
        self.form.addRow("Effects", self.effects)
        self.form.addRow(
            "Risk before mitigation",
            row_of([self.severity_before, self.probability_before, self.risk_before]),
        )
        self.form.addRow("Mitigations", self.mitigations)
        self.form.addRow("Minimizing procedures", self.minimizing)
        self.form.addRow("Emergency procedures", self.emergency)
        self.form.addRow(
            "Risk after mitigation",
            row_of([self.severity_after, self.probability_after, self.risk_after]),
        )
        for box in (
            self.severity_before,
            self.probability_before,
            self.severity_after,
            self.probability_after,
        ):
            box.currentIndexChanged.connect(self._show_risk)
        self._show_risk()
        self.resize(720, 640)

    def _show_risk(self) -> None:
        for severity, probability, label in (
            (self.severity_before, self.probability_before, self.risk_before),
            (self.severity_after, self.probability_after, self.risk_after),
        ):
            cell = (severity.currentData(), probability.currentData())
            label.setText(risk_text(None if None in cell else self._matrix[cell]))
            label.setMinimumWidth(80)

    def save(self) -> bool:
        content = build(
            HazardInput,
            description=self.description.text(),
            causes=self.causes.toPlainText(),
            effects=self.effects.toPlainText(),
            mitigations=self.mitigations.toPlainText(),
            minimizing_procedures=self.minimizing.toPlainText(),
            emergency_procedures=self.emergency.toPlainText(),
            severity_before=self.severity_before.currentData(),
            probability_before=self.probability_before.currentData(),
            severity_after=self.severity_after.currentData(),
            probability_after=self.probability_after.currentData(),
        )
        if self._hazard is None:
            self._context.hazards.add_hazard(self._ftha.id, content, self._actor)
        else:
            self._context.hazards.update_hazard(self._hazard.id, content, self._actor)
        self._context.refresh()
        return True


class SuggestionsDialog(FormDialog):
    """Library hazards that match the test points, to copy into the analysis (SRS-HA-004)."""

    def __init__(
        self, context: AppContext, actor: Actor, ftha: Ftha, parent: QWidget | None = None
    ) -> None:
        super().__init__(f"Suggested hazards for {ftha.label}", "Copy selected", parent)
        self._context, self._actor, self._ftha = context, actor, ftha
        disclaimer = QLabel(DISCLAIMER)
        disclaimer.setObjectName("notice")
        disclaimer.setWordWrap(True)
        self.suggestions = context.hazards.suggestions(ftha.id)
        self.table = record_table(["Hazard", "Default risk rating", "Why suggested"], stretch=0)
        self.table.setMinimumHeight(330)
        self.table.setRowCount(len(self.suggestions))
        for row, item in enumerate(self.suggestions):
            hazard = item.hazard
            name = QTableWidgetItem(f"{hazard.number}: {hazard.description}")
            name.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            name.setCheckState(Qt.CheckState.Unchecked)
            details = f"Causes: {hazard.causes}\nEffects: {hazard.effects}"
            name.setToolTip(f"{details}\nMitigations: {hazard.mitigations}")
            self.table.setItem(row, 0, name)
            rating = f"{severity_label(hazard.severity)}, {probability_label(hazard.probability)}"
            self.table.setItem(row, 1, QTableWidgetItem(rating))
            self.table.setItem(row, 2, QTableWidgetItem("; ".join(item.reasons)))
        self.form.addRow(disclaimer)
        self.form.addRow(self.table)
        self.resize(860, 500)

    def save(self) -> bool:
        chosen = [
            item.hazard.id
            for row, item in enumerate(self.suggestions)
            if (cell := self.table.item(row, 0)) and cell.checkState() is Qt.CheckState.Checked
        ]
        if not chosen:
            raise ValidationError("Tick at least one hazard.")
        self._context.hazards.add_from_library(self._ftha.id, chosen, self._actor)
        self._context.refresh()
        return True


class RejectDialog(FormDialog):
    def __init__(
        self, context: AppContext, actor: Actor, ftha: Ftha, parent: QWidget | None = None
    ) -> None:
        super().__init__(f"Reject {ftha.label}", "Reject", parent)
        self._context, self._actor, self._ftha = context, actor, ftha
        self.reason = text_area()
        self.form.addRow("Reason", self.reason)

    def save(self) -> bool:
        self._context.hazards.reject(self._ftha.id, self.reason.toPlainText(), self._actor)
        self._context.refresh()
        return True


def risk_text(level: RiskLevel | None) -> str:
    return "Not rated" if level is None else level.name.capitalize()


def _severities(selected: Severity | None) -> QComboBox:
    return rating_choice([(severity_label(item), item) for item in Severity], selected)


def _probabilities(selected: Probability | None) -> QComboBox:
    return rating_choice([(probability_label(item), item) for item in Probability], selected)


def rating_choice(options: Iterable[tuple[str, Enum]], selected: Enum | None) -> QComboBox:
    box = QComboBox()
    box.addItem("Not rated", None)
    for index, (text, value) in enumerate(options, start=1):
        box.addItem(text, value)
        if value is selected:
            box.setCurrentIndex(index)
    return box
