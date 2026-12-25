"""Forms of the Requirements screen."""

from PySide6.QtWidgets import QLabel, QLineEdit, QWidget

from ftms.domain.people import Actor
from ftms.domain.requirements import Priority, SpeedType
from ftms.domain.statuses import RequirementStatus
from ftms.domain.units import Quantity, unit_label
from ftms.services.inputs import RequirementInput, build
from ftms.services.programs import Program
from ftms.services.requirements import Requirement
from ftms.ui.context import AppContext
from ftms.ui.widgets.forms import (
    FormDialog,
    NumberEdit,
    choice,
    configuration_choice,
    row_of,
    text_area,
    typed_choice,
)


class RequirementDialog(FormDialog):
    """Submits a new requirement, edits a Submitted one, or resubmits a returned one."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        requirement: Requirement | None = None,
        parent: QWidget | None = None,
    ) -> None:
        title = f"Edit {requirement.number}" if requirement else "New flight test requirement"
        editing = requirement is not None and requirement.status is RequirementStatus.SUBMITTED
        self._save_text = "Save" if editing else "Submit"
        super().__init__(title, self._save_text, parent)
        self._context, self._actor, self._program = context, actor, program
        self._requirement = requirement
        self._shown_warnings: list[str] = []
        old = requirement.content if requirement else None
        units = program.details.unit_system
        altitude, weight = Quantity.ALTITUDE, Quantity.WEIGHT

        self.title = QLineEdit(old.title if old else "")
        self.discipline = typed_choice(
            context.requirements.disciplines(), old.discipline if old else "", "Choose or type"
        )
        self.requester = QLineEdit(old.requester if old else actor.name)
        self.priority = choice(Priority, old.priority if old else None)
        self.objective = text_area(old.objective if old else "")
        self.parameters = text_area(old.parameters if old else "")
        self.alt_min = NumberEdit(old.alt_min_m if old else None, altitude, units)
        self.alt_max = NumberEdit(old.alt_max_m if old else None, altitude, units)
        self.speed_type = choice(SpeedType, old.speed_type if old else SpeedType.KCAS)
        self.speed_min = NumberEdit(old.speed_min if old else None)
        self.speed_max = NumberEdit(old.speed_max if old else None)
        self.weight = NumberEdit(old.weight_kg if old else None, weight, units)
        self.cg = NumberEdit(old.cg_pct_mac if old else None)
        self.configuration = configuration_choice(
            context.programs.configurations(program.id), old.configuration_id if old else None
        )
        self.success_criteria = text_area(old.success_criteria if old else "")
        self.cert_reference = QLineEdit(old.cert_reference if old else "")
        self.cert_reference.setPlaceholderText("Optional, for example CS 25.103")

        self.procedure = text_area(old.procedure if old else "")
        self.procedure.setPlaceholderText("Optional, one step per line. Test cards start with it.")
        self.prerequisites = text_area(old.prerequisites if old else "")
        self.prerequisites.setPlaceholderText("Optional")

        self.form.addRow("Title", self.title)
        self.form.addRow("Discipline", self.discipline)
        self.form.addRow("Requester", self.requester)
        self.form.addRow("Priority", self.priority)
        self.form.addRow("Objective", self.objective)
        self.form.addRow("Parameters to measure", self.parameters)
        self.form.addRow(QLabel("Test conditions: leave a field blank if it does not apply."))
        altitude_label = f"Altitude ({unit_label(altitude, units)})"
        self.form.addRow(altitude_label, row_of([self.alt_min, QLabel("to"), self.alt_max]))
        speeds = [self.speed_min, QLabel("to"), self.speed_max, self.speed_type]
        self.form.addRow("Speed", row_of(speeds))
        self.form.addRow(f"Weight ({unit_label(weight, units)})", self.weight)
        self.form.addRow("CG (% MAC)", self.cg)
        self.form.addRow("Configuration", self.configuration)
        self.form.addRow("Success criteria", self.success_criteria)
        self.form.addRow("Certification reference", self.cert_reference)
        self.form.addRow("Test procedure", self.procedure)
        self.form.addRow("Prerequisites", self.prerequisites)
        if requirement and requirement.proposed_points:
            note = QLabel(
                f"The {len(requirement.proposed_points)} proposed test points stay as they were "
                "read from the PDF. You can edit them after the test is accepted."
            )
            note.setWordWrap(True)
            self.form.addRow(note)
        self.resize(640, 660)

    def save(self) -> bool:
        content = build(
            RequirementInput,
            title=self.title.text(),
            discipline=self.discipline.currentText(),
            requester=self.requester.text(),
            objective=self.objective.toPlainText(),
            parameters=self.parameters.toPlainText(),
            alt_min_m=self.alt_min.value(),
            alt_max_m=self.alt_max.value(),
            speed_type=self.speed_type.currentData(),
            speed_min=self.speed_min.value(),
            speed_max=self.speed_max.value(),
            weight_kg=self.weight.value(),
            cg_pct_mac=self.cg.value(),
            configuration_id=self.configuration.currentData(),
            success_criteria=self.success_criteria.toPlainText(),
            priority=self.priority.currentData(),
            cert_reference=self.cert_reference.text(),
            procedure=self.procedure.toPlainText(),
            prerequisites=self.prerequisites.toPlainText(),
        )
        requirements = self._context.requirements
        warnings = requirements.limit_warnings(self._program.id, content)
        if warnings and warnings != self._shown_warnings:
            self._shown_warnings = warnings
            self.show_message("Outside the program limits:\n" + "\n".join(warnings))
            self.save_button.setText(f"{self._save_text} anyway")
            return False
        if self._requirement is None:
            requirements.submit(self._program.id, content, self._actor)
        elif self._requirement.status is RequirementStatus.SUBMITTED:
            requirements.update(self._requirement.id, content, self._actor)
        else:
            requirements.resubmit(self._requirement.id, content, self._actor)
        self._context.refresh()
        return True


class ReturnDialog(FormDialog):
    """Asks for the reason when a requirement is returned (SRS-FTR-004)."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        requirement: Requirement,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Return {requirement.number}", "Return", parent)
        self._context, self._actor, self._requirement = context, actor, requirement
        self.reason = text_area()
        self.form.addRow("Reason", self.reason)

    def save(self) -> bool:
        self._context.requirements.return_to_requester(
            self._requirement.id, self.reason.toPlainText(), self._actor
        )
        self._context.refresh()
        return True
