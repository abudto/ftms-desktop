import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from ftms.domain.atmosphere import mach_to_kcas
from ftms.domain.statuses import TestPointStatus
from ftms.domain.units import UnitSystem
from ftms.services.inputs import LimitsInput, PointInput, RequirementInput
from ftms.ui.views.test_point_dialogs import GridDialog, PointDialog
from ftms.ui.views.test_points_view import PointsView
from ftms.ui.widgets.envelope_plot import EnvelopePlot


@pytest.fixture
def view(qtbot, context, program, accepted):
    context.open_program(program.id)
    view = PointsView(context)
    qtbot.addWidget(view)
    view.show()
    return view


@pytest.fixture
def add(points, program, accepted, fte):
    def create(**values):
        base = {"requirement_ids": (accepted,), "technique_code": "STALL", "title": "Stall"}
        [point] = points.create(program.id, [PointInput(**{**base, **values})], fte)
        return point

    return create


def check(dialog, row, on=True):
    state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
    dialog.requirements.item(row).setCheckState(state)


def choose_technique(dialog, code):
    dialog.technique.setCurrentIndex(dialog.technique.findData(code))


def test_SRS_TP_001_form_prefills_from_the_requirement(view, context, points, program, fte):
    dialog = PointDialog(context, fte, context.program, parent=view)
    dialog.show()
    dialog.accept()
    assert "requirement" in dialog.message.text().lower()

    check(dialog, 0)
    assert dialog.title.text() == "Level acceleration"
    assert (dialog.weight.value(), dialog.cg.value()) == (20000, 25)
    assert dialog.altitude.text() == ""
    assert "3,000 m to 6,000 m" in dialog.hint.text()
    choose_technique(dialog, "ACCEL")
    dialog.altitude.setText("4500")
    dialog.accept()
    assert not dialog.isVisible(), dialog.message.text()
    [point] = points.find(program.id)
    assert (point.number, point.content.alt_m) == ("FTR-001-01", 4500)
    assert view.table.item(0, 0).text() == "FTR-001-01"


def test_SRS_TP_001_another_requirement_replaces_only_untouched_values(
    view, context, requirements, program, ftr_required, fte
):
    values = {**ftr_required, "title": "Radio check"}
    second = requirements.submit(program.id, RequirementInput(**values), fte)
    requirements.start_review(second, fte)
    requirements.accept(second, fte)
    dialog = PointDialog(context, fte, context.program, parent=view)
    check(dialog, 0)
    dialog.cg.setText("30")
    check(dialog, 0, on=False)
    check(dialog, 1)
    assert dialog.title.text() == "Radio check"
    assert dialog.weight.value() is None  # nothing left over from the first requirement
    assert dialog.cg.value() == 30


def test_SRS_TP_008_form_warns_before_it_saves(view, context, programs, points, program, add, fte):
    programs.set_limits(program.id, LimitsInput(max_alt_m=5000), fte)
    point = points.get(add())
    dialog = PointDialog(context, fte, context.program, point, view)
    dialog.show()
    dialog.altitude.setText("6000")
    dialog.accept()
    assert dialog.isVisible()
    assert "above the maximum" in dialog.message.text()
    assert points.get(point.id).content.alt_m is None
    dialog.accept()
    assert not dialog.isVisible()
    assert points.get(point.id).content.alt_m == 6000


def test_SRS_TP_009_grid_shows_a_preview_first(view, context, points, program, fte):
    dialog = GridDialog(context, fte, context.program, view)
    dialog.show()
    check(dialog, 0)
    choose_technique(dialog, "ACCEL")
    dialog.altitudes.setText("3000 6000 9000")
    dialog.speeds.setText("200, 250")
    dialog.accept()
    assert "separated by spaces" in dialog.message.text()

    dialog.speeds.setText("200 250")
    dialog.accept()
    assert dialog.preview.rowCount() == 6
    assert points.find(program.id) == []
    dialog.speeds.setText("200 250 300")
    dialog.accept()  # the input changed, so it shows a new preview
    assert dialog.preview.rowCount() == 9
    assert points.find(program.id) == []
    dialog.accept()
    assert not dialog.isVisible()
    assert view.table.rowCount() == 9


def test_SRS_TP_010_locked_point_only_offers_notes(view, context, points, add, set_status, fte):
    point = add(alt_m=4000)
    set_status(point, TestPointStatus.READY)
    context.refresh()
    view.table.selectRow(0)
    assert view.edit_button.isVisible()
    assert not view.delete_button.isVisible()

    dialog = PointDialog(context, fte, context.program, view.selected(), view)
    dialog.show()
    assert not dialog.altitude.isEnabled() and not dialog.runs.isEnabled()
    dialog.notes.setPlainText("Smooth air needed")
    dialog.accept()
    assert not dialog.isVisible(), dialog.message.text()
    assert points.get(point).content.notes == "Smooth air needed"


@pytest.mark.parametrize(("answer", "left"), [("No", 1), ("Yes", 0)])
def test_SRS_TP_011_delete_asks_first(view, context, add, monkeypatch, answer, left):
    add()
    context.refresh()
    view.table.selectRow(0)
    reply = QMessageBox.StandardButton[answer]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: reply)
    view.delete_button.click()
    assert view.table.rowCount() == left


def test_SRS_TP_007_plot_converts_mach_and_counts_what_is_missing(qtbot, points, program, add):
    add(alt_m=3048, speed=200)
    add(alt_m=9144, speed=0.7, speed_type="Mach")
    add(alt_m=3048)
    plot = EnvelopePlot()
    qtbot.addWidget(plot)
    limits = LimitsInput(vmo_kcas=340, mmo=0.82, max_alt_m=12000)
    plot.show_points(points.find(program.id), limits, UnitSystem.IMPERIAL)
    assert list(plot.shown.values()) == [
        (200, pytest.approx(10_000)),
        (pytest.approx(mach_to_kcas(0.7, 9144)), pytest.approx(30_000)),
    ]
    assert plot.note.text().startswith("1 of 3 points not shown")


def test_SRS_TP_007_selecting_in_the_plot_selects_the_row(view, context, add):
    add(alt_m=3000, speed=200)
    second = add(alt_m=4000, speed=200)
    context.refresh()
    view.plot.point_clicked.emit(second)
    assert view.selected().id == second
    assert "FTR-001-02" in view.detail.toPlainText()
