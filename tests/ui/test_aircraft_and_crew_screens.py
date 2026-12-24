import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox

from ftms.domain.people import CrewFunction
from ftms.services.inputs import CrewInput
from ftms.services.sample import load_sample
from ftms.ui.views import program_dialogs
from ftms.ui.views.aircraft_view import AircraftDialog, AircraftView
from ftms.ui.views.crew_view import CrewDialog, CrewView
from ftms.ui.views.flight_log_view import FlightDetailsDialog
from ftms.ui.views.hazard_view import HazardView
from ftms.ui.views.program_dialogs import ProgramDialog, RiskMatrixDialog
from ftms.ui.views.sequence_view import FlightDialog


@pytest.fixture
def yes(monkeypatch):
    answer = QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer)


def items(box):
    return [box.itemText(index) for index in range(box.count())]


def test_SRS_AC_001_aircraft_is_added_and_retired_on_the_screen(qtbot, context, fte, yes):
    view = AircraftView(context)
    qtbot.addWidget(view)
    dialog = AircraftDialog(context, fte, parent=view)
    dialog.type.setText("DX-1")
    dialog.accept()
    assert dialog.message.text() == "Registration is required."
    dialog.registration.setText("SN 001")
    dialog.weight.setText("16000")
    dialog.accept()
    assert [view.table.item(0, column).text() for column in (1, 3)] == ["SN 001", "16,000 kg"]

    view.table.selectRow(0)
    view.active_button.click()  # SRS-AC-004
    assert view.table.rowCount() == 0
    view.show_retired.setChecked(True)
    view.table.selectRow(0)
    assert view.active_button.text() == "Restore"
    view.active_button.click()
    assert view.active_button.text() == "Retire…"


def test_new_aircraft_can_be_added_from_the_program_form(
    qtbot, context, new_aircraft, fte, monkeypatch
):
    new_aircraft("SN 001")

    class Added(AircraftDialog):
        def exec(self):
            self.saved_id = new_aircraft("SN 002")
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(program_dialogs, "AircraftDialog", Added)
    dialog = ProgramDialog(context, fte)
    qtbot.addWidget(dialog)
    dialog.name.setText("Demo")
    dialog.aircraft.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.new_aircraft_button.click()
    dialog.accept()
    assert [item.content.registration for item in context.program.aircraft] == ["SN 001", "SN 002"]


def test_SRS_CREW_003_crew_of_a_flight_comes_from_the_crew_list(
    qtbot, context, program, new_flight, fte
):
    context.open_program(program.id)
    empty = FlightDialog(context, fte, context.program)
    qtbot.addWidget(empty)
    assert "Crew screen" in empty.pilot.placeholderText()

    view = CrewView(context)
    qtbot.addWidget(view)
    for name, function in (("Kim Example", "Pilot"), ("Sam Sample", "Flight test engineer")):
        dialog = CrewDialog(context, fte, parent=view)
        dialog.name.setText(name)
        dialog.function.setCurrentText(function)
        dialog.accept()
    assert view.table.rowCount() == 2

    planned = FlightDialog(context, fte, context.program)
    qtbot.addWidget(planned)
    assert (items(planned.pilot), items(planned.fte)) == (["Kim Example"], ["Sam Sample"])
    assert items(planned.copilot) == ["None", "Kim Example"]
    assert planned.aircraft.currentText() == "DX-1, SN 001"  # the only one of this program
    assert planned.fte.currentText() == "Sam Sample"
    planned.number.setText("F001")
    planned.accept()
    assert planned.message.text() == "Pilot is required."
    planned.pilot.setCurrentIndex(0)
    planned.accept()
    [flight] = context.flights.find(program.id)
    assert (flight.pilot, flight.copilot, flight.fte) == ("Kim Example", "", "Sam Sample")


def test_SRS_CREW_004_name_outside_the_crew_list_stays_in_the_log_form(qtbot, context, fte):
    context.open_program(load_sample(context.services))
    pat = next(item for item in context.crew.find() if item.content.name == "Pat Pilot")
    content = CrewInput(name="Pat Changed", function=CrewFunction.PILOT)
    context.crew.update(pat.id, content, fte)
    log = context.logs.get(context.flights.find(context.program.id)[1].id)
    dialog = FlightDetailsDialog(context, fte, context.program, log)
    qtbot.addWidget(dialog)
    assert dialog.pilot.currentText() == "Pat Pilot"
    assert "Pat Changed" in items(dialog.pilot)


def test_SRS_HA_007_risk_matrix_opens_from_the_hazard_screen(
    qtbot, context, programs, program, fte, monkeypatch
):
    opened = []
    monkeypatch.setattr(RiskMatrixDialog, "exec", lambda self: opened.append(self))
    context.open_program(program.id)
    view = HazardView(context)
    qtbot.addWidget(view)
    view.matrix_button.click()
    programs.archive(program.id, fte)
    context.refresh()
    view.matrix_button.click()
    writable, read_only = opened
    assert not writable.save_button.isHidden()
    assert read_only.save_button.isHidden()
    assert not any(box.isEnabled() for box in read_only.cells.values())
