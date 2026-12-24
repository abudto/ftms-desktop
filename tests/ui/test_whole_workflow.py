"""The last part of the workflow on the sample program, through the screens."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from ftms.domain.statuses import PointResult, TestPointStatus
from ftms.ui.main_window import MainWindow
from ftms.ui.views.flight_log_view import FlightDetailsDialog, FlightLogView, ResultDialog
from ftms.ui.views.program_view import ProgramView
from ftms.ui.views.reports_view import ReportsView
from ftms.ui.views.sequence_view import AddCardsDialog, SequenceView
from ftms.ui.views.test_point_dialogs import PrerequisitesDialog


@pytest.fixture
def window(qtbot, context):
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()
    window.findChild(ProgramView).sample_button.click()  # SRS-DAT-001
    return window


@pytest.fixture
def shown(monkeypatch):
    """Messages the user would see. Questions are answered with Yes."""
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args[2]))
    monkeypatch.setattr(QMessageBox, "information", lambda *args: messages.append(args[2]))
    yes = QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "question", lambda *_: yes)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda _: True)
    return messages


@pytest.fixture
def save_as(monkeypatch, tmp_path):
    def choose(name):
        path = tmp_path / name
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
        return path

    return choose


def test_sample_loads_in_one_action(window, context):
    assert context.program.details.name.startswith("Sample program")
    assert not window.findChild(ProgramView).sample_button.isVisibleTo(window)


def test_SRS_SEQ_003_gate_message_is_shown_on_the_screen(window, context, fte):
    window.open_screen("Sequence")
    view = window.findChild(SequenceView)
    view.table.selectRow(1)
    dialog = AddCardsDialog(context, fte, context.program, view.selected(), view)
    dialog.show()
    for row, card in enumerate(dialog.offered):
        if card.point.number == "FTR-002-01":
            dialog.table.item(row, 0).setCheckState(Qt.CheckState.Checked)
    dialog.accept()
    assert dialog.isVisible()
    assert "FTR-002-01 is covered by THA-003 rev 0, which is Draft." in dialog.message.text()
    assert len(view.selected().items) == 2


def test_from_sequence_to_report(window, context, shown, save_as, fte):
    sequence = window.findChild(SequenceView)
    window.open_screen("Sequence")
    sequence.table.selectRow(1)
    sequence.cards.selectRow(1)
    sequence.up_button.click()
    assert "needs FTR-001-02 first" in sequence.warnings.text()
    sequence.down_button.click()
    assert sequence.cards.item(1, 2).text().startswith("FTR-001-03")
    path = save_as("sequence.pdf")
    sequence.pdf_button.click()
    assert path.read_bytes().startswith(b"%PDF")

    window.open_screen("Flight log")
    view = window.findChild(FlightLogView)
    view.flight.setCurrentIndex(1)
    view._load()
    view.close_button.click()
    assert "takeoff and landing" in shown[-1]
    details = FlightDetailsDialog(context, fte, context.program, view.log, view)
    details.takeoff.setText("9.30")
    details.accept()
    assert "enter a UTC time" in details.message.text()
    details.takeoff.setText("09:30")
    details.landing.setText("11:00")
    details.accept()
    assert "2026-12-29 09:30Z" in view.summary.toPlainText()
    for row in range(2):
        view.cards.selectRow(row)
        dialog = ResultDialog(context, fte, view.log, view.selected(), view)
        dialog.result_box.setCurrentText(PointResult.GOOD.value)
        dialog.start.setText("10:00")
        dialog.end.setText("11:30" if row else "10:05")
        dialog.accept()
        assert not dialog.message.text()
    assert "TC-003" in view.warnings.text()
    view.close_button.click()
    assert view.log.flight.closed
    assert view.entry_button.text() == "Add note…"

    window.open_screen("Reports")
    reports = window.findChild(ReportsView)
    reports.reports.flight.setCurrentIndex(1)
    reports.reports.debrief.setPlainText("All points are good.")
    path = save_as("report.pdf")
    reports.reports.export_button.click()
    assert path.read_bytes().startswith(b"%PDF")
    assert context.logs.get(view.log.flight.id).debrief_summary == "All points are good."
    status = reports.matrix.status
    status.setCurrentIndex(status.findData(TestPointStatus.CLEARED))
    assert reports.matrix.table.rowCount() == 4
    path = save_as("matrix.csv")
    reports.matrix.export_button.click()
    assert len(path.read_text(encoding="utf-8").splitlines()) == 5
    assert shown[1:] == []


def test_SRS_DATA_006_backup_from_the_screen(window, shown, save_as):
    path = save_as("backup.db")
    window.findChild(ProgramView).backup_button.click()
    assert path.read_bytes().startswith(b"SQLite format 3")
    assert "saved" in shown[-1]


def test_SRS_SEQ_004_prerequisites_are_edited_on_the_screen(window, context, points, flights, fte):
    [first, *_, last] = points.find(context.program.id)
    dialog = PrerequisitesDialog(context, fte, context.program, last, window)
    dialog.points.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.accept()
    assert [item.id for item in flights.prerequisites(last.id)] == [first.id]
