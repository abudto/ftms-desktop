"""Forms of the Program screen."""

from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QLineEdit, QPushButton, QWidget

from ftms.domain.people import Actor
from ftms.domain.risk import Probability, RiskLevel, Severity
from ftms.domain.units import Quantity, UnitSystem, unit_label
from ftms.services.inputs import ConfigurationInput, LimitsInput, ProgramInput, build
from ftms.services.programs import Configuration, Program
from ftms.ui.context import AppContext
from ftms.ui.views.aircraft_view import AircraftDialog
from ftms.ui.widgets.forms import (
    FormDialog,
    NumberEdit,
    checked_values,
    checklist,
    choice,
    fill_checklist,
    text_area,
)


class ProgramDialog(FormDialog):
    """Creates a program, or edits the one given."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Edit program" if program else "New program", "Save", parent)
        self._context, self._actor, self._program = context, actor, program
        details = program.details if program else None
        self.name = QLineEdit(details.name if details else "")
        self.aircraft = checklist([], [])
        self._show_aircraft(details.aircraft_ids if details else ())
        self.new_aircraft_button = QPushButton("New aircraft…")
        self.new_aircraft_button.clicked.connect(self._new_aircraft)
        self.description = text_area(details.description if details else "")
        self.objectives = text_area(details.objectives if details else "")
        self.units = choice(UnitSystem, details.unit_system if details else UnitSystem.SI)
        self.units.setToolTip("Altitude and weight. Speeds are always KCAS or Mach.")
        self.form.addRow("Program name", self.name)
        self.form.addRow("Aircraft", self.aircraft)
        self.form.addRow("", self.new_aircraft_button)
        self.form.addRow("Description", self.description)
        self.form.addRow("Objectives", self.objectives)
        self.form.addRow("Units", self.units)

    def save(self) -> bool:
        details = build(
            ProgramInput,
            name=self.name.text(),
            aircraft_ids=checked_values(self.aircraft),
            description=self.description.toPlainText(),
            objectives=self.objectives.toPlainText(),
            unit_system=self.units.currentData(),
        )
        if self._program is None:
            self._context.open_program(self._context.programs.create(details, self._actor))
        else:
            self._context.programs.update(self._program.id, details, self._actor)
            self._context.refresh()
        return True

    def _show_aircraft(self, selected: tuple[int, ...]) -> None:
        """List the aircraft that can be used, and those the program uses already."""
        used = self._program.details.aircraft_ids if self._program else ()
        offered = [
            (item.id, item.name)
            for item in self._context.aircraft.find(include_retired=True)
            if item.active or item.id in used
        ]
        fill_checklist(self.aircraft, offered, selected)

    def _new_aircraft(self) -> None:
        dialog = AircraftDialog(self._context, self._actor, parent=self)
        if dialog.exec() and dialog.saved_id is not None:
            self._show_aircraft((*checked_values(self.aircraft), dialog.saved_id))


class ConfigurationDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        configuration: Configuration | None = None,
        parent: QWidget | None = None,
    ) -> None:
        title = "Edit configuration" if configuration else "New configuration"
        super().__init__(title, "Save", parent)
        self._context, self._actor, self._program = context, actor, program
        self._configuration = configuration
        self.name = QLineEdit(configuration.name if configuration else "")
        self.name.setPlaceholderText("For example: Cruise, gear up, flaps 0")
        self.description = text_area(configuration.description if configuration else "")
        self.form.addRow("Name", self.name)
        self.form.addRow("Description", self.description)

    def save(self) -> bool:
        data = build(
            ConfigurationInput,
            name=self.name.text(),
            description=self.description.toPlainText(),
        )
        programs = self._context.programs
        if self._configuration is None:
            programs.add_configuration(self._program.id, data, self._actor)
        else:
            programs.update_configuration(self._configuration.id, data, self._actor)
        self._context.refresh()
        return True


class LimitsDialog(FormDialog):
    def __init__(
        self, context: AppContext, actor: Actor, program: Program, parent: QWidget | None = None
    ) -> None:
        super().__init__("Program limits", "Save", parent)
        self._context, self._actor, self._program = context, actor, program
        limits = context.programs.limits(program.id)
        self.fields = {}
        for name, label, quantity in limit_labels(program.details.unit_system):
            field = NumberEdit(getattr(limits, name), quantity, program.details.unit_system)
            self.fields[name] = field
            self.form.addRow(label, field)

    def save(self) -> bool:
        values = {name: field.value() for name, field in self.fields.items()}
        limits = build(LimitsInput, **values)
        self._context.programs.set_limits(self._program.id, limits, self._actor)
        self._context.refresh()
        return True


def limit_labels(units: UnitSystem) -> list[tuple[str, str, Quantity | None]]:
    """Field name, label with its unit, and the quantity to convert."""
    altitude = unit_label(Quantity.ALTITUDE, units)
    weight = unit_label(Quantity.WEIGHT, units)
    return [
        ("vmo_kcas", "Vmo (KCAS)", None),
        ("mmo", "Mmo (Mach)", None),
        ("max_alt_m", f"Maximum altitude ({altitude})", Quantity.ALTITUDE),
        ("min_weight_kg", f"Minimum weight ({weight})", Quantity.WEIGHT),
        ("max_weight_kg", f"Maximum weight ({weight})", Quantity.WEIGHT),
        ("cg_fwd_pct_mac", "Forward CG limit (% MAC)", None),
        ("cg_aft_pct_mac", "Aft CG limit (% MAC)", None),
        ("nz_min", "Minimum load factor (g)", None),
        ("nz_max", "Maximum load factor (g)", None),
        ("stall_speed_kcas", "Stall speed (KCAS), for hazard suggestions", None),
    ]


class RiskMatrixDialog(FormDialog):
    """The matrix that turns severity and probability into a risk level.

    Without an actor it can only be read.
    """

    def __init__(
        self,
        context: AppContext,
        actor: Actor | None,
        program: Program,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Risk matrix", "Save", parent)
        self._context, self._actor, self._program = context, actor, program
        hint = QLabel(
            "The risk level of every hazard in this program comes from this matrix. "
            "A change updates Draft and Rejected analyses only."
        )
        hint.setWordWrap(True)
        self.form.addRow(hint)
        self.save_button.setVisible(actor is not None)
        self.cells: dict[tuple[Severity, Probability], QComboBox] = {}
        grid = QGridLayout()
        for column, severity in enumerate(Severity, start=1):
            grid.addWidget(QLabel(severity_label(severity)), 0, column)
        for row, probability in enumerate(Probability, start=1):
            grid.addWidget(QLabel(probability_label(probability)), row, 0)
        for (severity, probability), level in context.programs.risk_matrix(program.id).items():
            box = QComboBox()
            for option in RiskLevel:
                box.addItem(option.name.capitalize(), option)
            box.setCurrentText(level.name.capitalize())
            box.setEnabled(actor is not None)
            self.cells[severity, probability] = box
            grid.addWidget(box, list(Probability).index(probability) + 1, int(severity))
        self.form.addRow(grid)
        self.setMinimumWidth(760)

    def save(self) -> bool:
        if self._actor is None:
            return False
        matrix = {cell: RiskLevel(box.currentData()) for cell, box in self.cells.items()}
        self._context.programs.set_risk_matrix(self._program.id, matrix, self._actor)
        self._context.refresh()
        return True


def severity_label(severity: Severity) -> str:
    return f"{severity.value} {severity.name.capitalize()}"


def probability_label(probability: Probability) -> str:
    return f"{probability.value} {probability.name.replace('_', ' ').capitalize()}"
