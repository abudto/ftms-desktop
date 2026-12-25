import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from ftms.documents.requirement_reader import read_requirements
from ftms.ui.main_window import MainWindow
from ftms.ui.views import requirements_view
from ftms.ui.views.import_dialog import ImportDialog
from ftms.ui.views.requirements_view import RequirementsView
from ftms.ui.views.test_points_view import PointsView


@pytest.fixture
def new_dialog(qtbot, context, program, requirement_pdf, fte):
    context.open_program(program.id)

    def create():
        document = read_requirements(requirement_pdf())
        dialog = ImportDialog(context, fte, context.program, document)
        qtbot.addWidget(dialog)
        return dialog

    return create


def test_SRS_FTR_009_preview_is_shown_before_anything_is_saved(new_dialog, context, program):
    dialog = new_dialog()
    assert dialog.save_button.text() == "Import 2 tests"
    assert "Its 9 test points" in dialog.message.text()
    assert dialog.points.rowCount() == 3
    dialog.requirements.selectRow(1)
    assert dialog.points.rowCount() == 6
    assert dialog.points.item(1, 2).text() == "15,000 ft"
    assert context.requirements.find(program.id) == []


def test_SRS_FTR_010_only_ticked_requirements_are_imported_once(new_dialog, context, program):
    dialog = new_dialog()
    dialog.requirements.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
    dialog.techniques[0].setEditText("")  # a technique is optional
    dialog.accept()
    [requirement] = context.requirements.find(program.id)
    assert (requirement.content.discipline, requirement.content.priority) == ("Performance", "High")

    again = new_dialog()
    assert again.requirements.item(0, 4).text() == "FTR-DEMO-TP-001 (already here)"
    assert again.save_button.text() == "Import 1 tests"


def test_SRS_TP_012_from_import_to_test_matrix(qtbot, new_dialog, context, program):
    new_dialog().accept()
    view = RequirementsView(context)
    qtbot.addWidget(view)
    view.tree.setCurrentItem(view.tree.topLevelItem(0).child(1))
    view.review_button.click()
    assert view.accept_button.text() == "Accept and create 6 points"
    view.accept_button.click()

    points = PointsView(context)
    qtbot.addWidget(points)
    assert points.matrix.table.rowCount() == 6
    assert points.requirement.itemText(1) == "FTR-DEMO, all tests"
    points.requirement.setCurrentIndex(1)
    assert points.matrix.table.rowCount() == 6
    points.requirement.setCurrentIndex(2)
    columns = points.matrix.matrix.columns
    assert "Flight Segment" in columns
    assert points.matrix.table.columnCount() == len(columns)
    points.filter.setCurrentText("Cleared")
    assert points.matrix.table.rowCount() == 0


def test_SRS_FTR_009_a_file_that_cannot_be_read_gives_a_message(
    qtbot, context, program, tmp_path, monkeypatch
):
    context.open_program(program.id)
    path = tmp_path / "wrong.pdf"
    path.write_text("not a PDF")
    shown = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    monkeypatch.setattr(requirements_view, "ImportDialog", None)
    view = RequirementsView(context)
    qtbot.addWidget(view)
    view.import_button.click()
    assert "cannot be read" in shown[0]


@pytest.fixture
def imported(qtbot, new_dialog, context):
    new_dialog().accept()
    view = RequirementsView(context)
    qtbot.addWidget(view)
    view.show()
    return view


def texts(item):
    return [item.text(column) for column in range(item.columnCount())]


def test_SRS_FTR_013_document_is_one_requirement_with_tests_and_points(imported):
    tree = imported.tree
    assert tree.topLevelItemCount() == 1
    document = tree.topLevelItem(0)
    assert not document.isExpanded()
    assert document.text(0) == "FTR-DEMO: FTR-DEMO-01 (Rev A)"
    assert texts(document)[1:] == ["9", "Submitted"]
    assert [document.child(n).text(0) for n in range(document.childCount())] == [
        "FTR-DEMO-TP-001: Stall Speed Determination",
        "FTR-DEMO-TP-002: Steady Climb Gradient",
    ]
    climb = document.child(1)
    assert climb.childCount() == 6
    assert climb.child(0).text(0) == "CLB-01: Saw-tooth climb, 5,000 ft"
    assert climb.child(0).text(2) == "Proposed"
    tree.setCurrentItem(climb.child(0))
    assert "Saw-tooth climb" in imported.detail.toPlainText()
    assert not any(button.isVisible() for button in imported._action_buttons())


def test_SRS_FTR_014_whole_document_is_reviewed_in_two_steps(imported, context, program):
    tree = imported.tree
    tree.topLevelItem(0).setExpanded(True)
    tree.setCurrentItem(tree.topLevelItem(0))
    assert "2 (2 Submitted)" in imported.detail.toPlainText()
    assert imported.review_button.text() == "Start review of 2 tests"
    imported.review_button.click()
    assert imported.accept_button.text() == "Accept 2 tests and create 9 points"
    assert not imported.return_button.isVisible()
    imported.accept_button.click()

    document = tree.topLevelItem(0)
    assert document.isExpanded()  # the tree stays as the user left it
    assert document.isSelected()
    assert texts(document)[1:] == ["9", "Planned"]
    assert document.child(1).child(0).text(0) == "FTR-DEMO-TP-002-01: Saw-tooth climb, 5,000 ft"
    assert document.child(1).child(0).text(2) == "Planned"
    assert len(context.points.find(program.id)) == 9
    assert not any(button.isVisible() for button in imported._action_buttons())


def test_SRS_FTR_013_status_filter_keeps_the_matching_tests(imported):
    imported.tree.setCurrentItem(imported.tree.topLevelItem(0).child(0))
    imported.review_button.click()
    imported.filter.setCurrentText("Under review")
    document = imported.tree.topLevelItem(0)
    assert (document.childCount(), document.text(2)) == (1, "Submitted")
    imported.filter.setCurrentText("Planned")
    assert imported.tree.topLevelItemCount() == 0


def test_SRS_FTR_010_requirement_id_can_be_changed_before_the_import(new_dialog, context, program):
    dialog = new_dialog()
    assert dialog.short_name.text() == "FTR-DEMO"
    dialog.short_name.setText("ftr-perf-tc")
    assert dialog.requirements.item(1, 4).text() == "FTR-PERF-TC-TP-002"
    dialog.accept()
    [first, _] = context.requirements.find(program.id)
    assert first.number == "FTR-PERF-TC-TP-001"
    again = new_dialog()
    assert (again.short_name.text(), again.short_name.isEnabled()) == ("FTR-PERF-TC", False)


def test_SRS_TP_013_points_open_from_the_requirements_screen(qtbot, imported, context):
    imported.tree.setCurrentItem(imported.tree.topLevelItem(0))
    assert not imported.points_button.isVisible()
    imported.review_button.click()
    imported.accept_button.click()

    window = MainWindow(context)
    qtbot.addWidget(window)
    requirements = window.findChild(RequirementsView)
    tree, points = requirements.tree, window.points
    points.filter.setCurrentText("Cleared")  # the points must show, whatever was chosen before
    climb = tree.topLevelItem(0).child(1)
    tree.setCurrentItem(climb)
    requirements.points_button.click()
    assert window.screen_name == "Test points"
    assert points.table.rowCount() == 6

    point = climb.child(2)
    tree.setCurrentItem(point)
    tree.itemDoubleClicked.emit(point, 0)
    assert points.selected().number == point.text(0).partition(":")[0]
    assert points.table.rowCount() == 9

    tree.setCurrentItem(tree.topLevelItem(0))
    requirements.points_button.click()
    assert points.requirement.currentText() == "FTR-DEMO, all tests"


def test_SRS_TP_012_whole_program_is_exported_whatever_the_filters(
    qtbot, imported, context, tmp_path, monkeypatch
):
    imported.tree.setCurrentItem(imported.tree.topLevelItem(0))
    imported.review_button.click()
    imported.accept_button.click()
    view = PointsView(context)
    qtbot.addWidget(view)
    view.requirement.setCurrentIndex(2)
    suggested = []

    def choose(_parent, _title, name, _kind):
        suggested.append(name)
        return str(tmp_path / f"{len(suggested)}.csv"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda _: True)
    view.matrix.export_button.click()
    view.matrix.program_button.click()
    lines = [
        (tmp_path / name).read_text(encoding="utf-8").splitlines() for name in ("1.csv", "2.csv")
    ]
    assert [len(file) for file in lines] == [1 + 3, 1 + 9]
    assert lines[1][1].startswith("FTR-DEMO-TP-001-01,FTR-DEMO-TP-001,")
    assert suggested[0].endswith("Test matrix FTR-DEMO-TP-001.csv")
    assert context.program.details.name in suggested[1]


def test_SRS_FTR_016_whole_document_can_be_deleted_until_its_review(imported, monkeypatch):
    tree, asked = imported.tree, []
    tree.setCurrentItem(tree.topLevelItem(0).child(0))
    imported.review_button.click()
    tree.setCurrentItem(tree.topLevelItem(0))
    assert not imported.delete_button.isVisible()  # one test is under review
    tree.setCurrentItem(tree.topLevelItem(0).child(1))
    assert imported.delete_button.isVisible()

    def ask(_parent, _title, text):
        asked.append(text)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", ask)
    imported.delete_button.click()
    assert asked == ["Delete FTR-DEMO-TP-002: Steady Climb Gradient? This cannot be undone."]
    assert tree.topLevelItem(0).childCount() == 1


def test_SRS_FTR_011_user_chooses_which_lists_are_split(new_dialog, context, program):
    dialog = new_dialog()
    dialog.requirements.selectRow(1)
    cell = dialog.splits.item(0, 1)
    assert cell.text() == "5,000 ft | 15,000 ft"
    cell.setCheckState(Qt.CheckState.Unchecked)
    assert dialog.points.rowCount() == 5
    assert dialog.requirements.item(1, 3).text() == "5"
    assert "Its 8 test points" in dialog.message.text()
    dialog.requirements.selectRow(0)
    dialog.requirements.selectRow(1)
    assert dialog.splits.item(0, 1).checkState() is Qt.CheckState.Unchecked  # remembered

    dialog.discipline.setEditText("Flight characteristics")
    dialog.accept()
    _, climb = context.requirements.find(program.id)
    assert len(climb.proposed_points) == 5
    assert climb.content.discipline == "Flight characteristics"
