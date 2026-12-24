import pytest
from PySide6.QtWidgets import QMessageBox

from ftms.domain.statuses import RequirementStatus
from ftms.services.inputs import LimitsInput, RequirementInput
from ftms.ui.views.requirement_dialogs import RequirementDialog, ReturnDialog
from ftms.ui.views.requirements_view import RequirementsView


@pytest.fixture
def view(qtbot, context, program):
    context.open_program(program.id)
    view = RequirementsView(context)
    qtbot.addWidget(view)
    view.show()
    return view


def visible_actions(view):
    return [button.text() for button in view._action_buttons() if button.isVisible()]


def test_SRS_FTR_003_screen_offers_only_the_allowed_steps(
    view, context, requirements, program, ftr_values, fte
):
    requirements.submit(program.id, RequirementInput(**ftr_values), fte)
    context.refresh()
    assert visible_actions(view) == []
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    assert visible_actions(view) == ["Delete…", "Edit…", "Start review"]
    view.review_button.click()
    assert visible_actions(view) == ["Return…", "Accept"]

    dialog = ReturnDialog(context, fte, view.selected(), view)
    dialog.show()
    dialog.reason.setPlainText("short")
    dialog.accept()
    assert dialog.isVisible()
    dialog.reason.setPlainText("Add the flap setting, please.")
    dialog.accept()
    assert visible_actions(view) == ["Edit and resubmit…"]
    assert "Add the flap setting" in view.detail.toPlainText()


def test_SRS_FTR_008_form_warns_before_it_submits(
    view, context, programs, requirements, program, ftr_values, fte
):
    programs.set_limits(program.id, LimitsInput(max_alt_m=5000), fte)
    ftr = requirements.submit(program.id, RequirementInput(**ftr_values), fte)
    requirements.start_review(ftr, fte)
    requirements.return_to_requester(ftr, "Lower the altitude, please.", fte)
    dialog = RequirementDialog(context, fte, context.program, requirements.get(ftr), view)
    dialog.show()

    dialog.title.setText("Level acceleration, revised")
    dialog.accept()
    assert dialog.isVisible()
    assert "above the maximum" in dialog.message.text()
    assert requirements.get(ftr).status is RequirementStatus.RETURNED

    dialog.accept()
    assert not dialog.isVisible()
    assert requirements.get(ftr).status is RequirementStatus.SUBMITTED


def test_typed_text_is_never_read_as_html(view, context, requirements, program, ftr_values, fte):
    values = {**ftr_values, "title": "Speed <b>250</b> & below"}
    requirements.submit(program.id, RequirementInput(**values), fte)
    context.refresh()
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    assert "Speed <b>250</b> & below" in view.detail.toPlainText()


def test_SRS_FTR_001_submit_without_test_conditions(
    view, context, requirements, program, ftr_required, fte
):
    dialog = RequirementDialog(context, fte, context.program, parent=view)
    dialog.show()
    dialog.title.setText("Navigation and communication check")
    dialog.discipline.setCurrentText("Systems")
    dialog.priority.setCurrentText("Medium")
    for area in (dialog.objective, dialog.parameters, dialog.success_criteria):
        area.setPlainText("Filled in")
    dialog.accept()
    assert not dialog.isVisible(), dialog.message.text()

    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    text = view.detail.toPlainText()
    assert text.count("Not specified") == 5


def test_SRS_FTR_015_form_saves_an_edit_without_a_new_status(
    view, context, requirements, program, ftr_values, fte
):
    ftr = requirements.submit(program.id, RequirementInput(**ftr_values), fte)
    dialog = RequirementDialog(context, fte, context.program, requirements.get(ftr), view)
    assert dialog.save_button.text() == "Save"
    dialog.title.setText("Corrected title")
    dialog.accept()
    assert requirements.get(ftr).content.title == "Corrected title"
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    assert "Changed: Title" in view.detail.toPlainText()


def test_SRS_FTR_016_delete_asks_first(
    view, context, requirements, program, ftr_values, fte, monkeypatch
):
    requirements.submit(program.id, RequirementInput(**ftr_values), fte)
    context.refresh()
    view.tree.setCurrentItem(view.tree.topLevelItem(0))
    questions = []

    def answer(button):
        def ask(_parent, _title, text):
            questions.append(text)
            return button

        monkeypatch.setattr(QMessageBox, "question", ask)

    answer(QMessageBox.StandardButton.No)
    view.delete_button.click()
    assert questions[0].startswith("Delete FTR-001: ")
    assert view.tree.topLevelItemCount() == 1
    answer(QMessageBox.StandardButton.Yes)
    view.delete_button.click()
    assert view.tree.topLevelItemCount() == 0
    assert visible_actions(view) == []
