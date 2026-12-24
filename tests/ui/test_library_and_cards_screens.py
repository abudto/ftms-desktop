from PySide6.QtCore import Qt

from ftms.ui.views.cards_view import CardDialog, CardsView
from ftms.ui.views.library_view import LibraryHazardDialog, LibraryView


def test_SRS_HL_005_library_screen_edits_a_hazard(qtbot, context, library, fte):
    view = LibraryView(context)
    qtbot.addWidget(view)
    view.show()
    view.table.selectRow(0)
    dialog = LibraryHazardDialog(context, fte, view.selected(), view)
    dialog.show()
    dialog.causes.setPlainText("New cause")
    dialog.regions.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.accept()
    assert not dialog.isVisible(), dialog.message.text()
    assert view.table.item(0, 3).text() == "2"
    assert "New cause" in view.detail.toPlainText()


def test_SRS_CARD_005_cards_screen_shows_the_approval(
    qtbot, context, program, new_point, approve, fte
):
    first, second = new_point(data_requirements="Airspeed"), new_point(title="Second")
    context.open_program(program.id)
    view = CardsView(context)
    qtbot.addWidget(view)
    view.show()
    dialog = CardDialog(context, fte, context.program, parent=view)
    dialog.show()
    assert dialog.data.toPlainText() == "Airspeed"
    dialog.point.setCurrentIndex(1)
    assert dialog.data.toPlainText() == ""  # nothing left over from the first point
    dialog.accept()
    assert "Procedure steps" in dialog.message.text()
    dialog.procedure.setPlainText("Trim\nDecelerate")
    dialog.abort.setPlainText("Any wing drop")
    dialog.accept()
    assert view.table.item(0, 3).text() == "FTHA not approved"
    approve(first, second)
    context.refresh()
    assert view.table.item(0, 3).text() == "THA-001 rev 0 approved"
