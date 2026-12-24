import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from ftms.domain.units import Quantity, UnitSystem
from ftms.services.inputs import LimitsInput
from ftms.ui.views.program_dialogs import LimitsDialog, ProgramDialog
from ftms.ui.views.program_view import ProgramView
from ftms.ui.widgets.forms import NumberEdit


def test_SRS_PRG_001_create_a_program_from_the_form(qtbot, context, new_aircraft, fte):
    new_aircraft()
    dialog = ProgramDialog(context, fte)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.name.setText("Demo")
    dialog.accept()
    assert dialog.isVisible()
    assert "At least one aircraft is required." in dialog.message.text()

    dialog.aircraft.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.accept()
    assert not dialog.isVisible()
    assert context.program.details.name == "Demo"


def test_SRS_PRG_005_limits_are_entered_in_the_program_units(
    qtbot, context, programs, program, fte
):
    details = programs.get(program.id).details
    imperial = details.model_copy(update={"unit_system": UnitSystem.IMPERIAL})
    programs.update(program.id, imperial, fte)
    context.open_program(program.id)

    dialog = LimitsDialog(context, fte, context.program)
    qtbot.addWidget(dialog)
    dialog.fields["max_alt_m"].setText("35000")
    dialog.accept()
    assert programs.limits(program.id).max_alt_m == pytest.approx(10668)
    reopened = LimitsDialog(context, fte, context.program)
    qtbot.addWidget(reopened)
    assert reopened.fields["max_alt_m"].text() == "35000"


def test_untouched_number_keeps_its_exact_value(qtbot):
    field = NumberEdit(10000 / 3, Quantity.ALTITUDE, UnitSystem.IMPERIAL)
    qtbot.addWidget(field)
    assert field.value() == 10000 / 3


def test_SRS_PRG_004_archived_program_cannot_be_edited_on_screen(
    qtbot, context, programs, program, fte
):
    programs.set_limits(program.id, LimitsInput(mmo=0.8), fte)
    context.open_program(program.id)
    view = ProgramView(context)
    qtbot.addWidget(view)
    buttons = [view.edit_button, view.limits_button, view.archive_button]
    assert all(button.isEnabled() for button in buttons)

    programs.archive(program.id, fte)
    context.refresh()
    assert not any(button.isEnabled() for button in buttons)
    assert "archived" in view.notice.text()


def test_long_text_is_not_cut_off(qtbot, context, programs, program, fte):
    text = "Synthetic business jet used to show every step of the workflow. " * 6
    details = programs.get(program.id).details
    programs.update(program.id, details.model_copy(update={"description": text.strip()}), fte)
    context.open_program(program.id)
    view = ProgramView(context)
    qtbot.addWidget(view)
    view.resize(900, 600)
    view.show()

    [label] = [item for item in view.findChildren(QLabel) if item.text() == text.strip()]
    qtbot.waitUntil(lambda: label.height() >= label.heightForWidth(label.width()))
    assert label.width() > 500
