import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from ftms.domain.risk import Probability, Severity
from ftms.domain.statuses import FthaStatus
from ftms.services.hazards import DISCLAIMER
from ftms.services.inputs import PointInput
from ftms.ui.views.hazard_dialogs import FthaDialog, HazardDialog, SuggestionsDialog
from ftms.ui.views.hazard_view import HazardView


@pytest.fixture
def view(qtbot, context, points, program, accepted, fte):
    content = PointInput(requirement_ids=(accepted,), technique_code="STALL", title="Stall")
    points.create(program.id, [content], fte)
    context.open_program(program.id)
    view = HazardView(context)
    qtbot.addWidget(view)
    view.show()
    return view


def visible(view):
    buttons = view._hazard_buttons() + view._ftha_buttons()
    return [button.text() for button in buttons if button.isVisible()]


def test_analysis_from_draft_to_new_revision(
    view, context, hazards, program, fte, approver, monkeypatch
):
    dialog = FthaDialog(context, fte, context.program, parent=view)
    dialog.show()
    dialog.title.setText("Stalls, clean")
    dialog.points.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.accept()
    assert not dialog.isVisible(), dialog.message.text()
    view.table.selectRow(0)
    assert "Submit" in visible(view) and "Approve" not in visible(view)

    suggestions = SuggestionsDialog(context, fte, view.selected(), view)
    labels = [label.text() for label in suggestions.findChildren(type(suggestions.message))]
    assert DISCLAIMER in labels  # SRS-HA-013
    suggestions.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    suggestions.accept()
    assert view.hazards.rowCount() == 1

    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    view.submit_button.click()
    assert "rate the risk" in shown[0]

    view.hazards.selectRow(0)
    form = HazardDialog(context, fte, context.program, view.selected(), view.selected_hazard())
    form.severity_after.setCurrentIndex(form.severity_after.findData(Severity.MAJOR))
    index = form.probability_after.findData(Probability.EXTREMELY_REMOTE)
    form.probability_after.setCurrentIndex(index)
    assert form.risk_after.text() == "Low"
    form.accept()
    view.submit_button.click()
    assert visible(view) == ["PDF…", "Reject…", "Approve"]

    view.approve_button.click()
    assert "acting as Approver" in shown[-1]
    context.set_actor(approver)
    view.approve_button.click()
    assert view.selected().status is FthaStatus.APPROVED
    assert visible(view) == ["PDF…", "New revision…"]
    assert approver.name in view.detail.toPlainText()

    context.set_actor(fte)
    reply = QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "question", lambda *_: reply)
    view.revise_button.click()
    assert view.table.rowCount() == 1
    view.show_old.setChecked(True)
    assert view.table.rowCount() == 2


def test_SRS_HA_001_form_says_when_techniques_differ(view, context, points, program, accepted, fte):
    content = PointInput(requirement_ids=(accepted,), technique_code="Dutch roll", title="Yaw")
    points.create(program.id, [content], fte)
    dialog = FthaDialog(context, fte, context.program, parent=view)
    dialog.points.item(0).setCheckState(Qt.CheckState.Checked)
    assert dialog.chosen.text() == "1 test points selected."
    dialog.points.item(1).setCheckState(Qt.CheckState.Checked)
    assert "techniques differ: Dutch roll, STALL" in dialog.chosen.text()
    dialog.shown.setCurrentIndex(1)
    assert not dialog.points.item(0).isHidden()
    dialog.title.setText("Both")
    dialog.accept()
    [ftha] = context.hazards.find(program.id)
    suggestions = SuggestionsDialog(context, fte, ftha, view)
    assert "no hazards for: Dutch roll" in suggestions.gaps.text()
