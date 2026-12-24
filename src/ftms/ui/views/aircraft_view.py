"""Aircraft screen: the list shared by all programs (SRS section 3.12)."""

from PySide6.QtWidgets import QLineEdit, QWidget

from ftms.domain.people import Actor
from ftms.domain.units import Quantity, UnitSystem, format_quantity, unit_label
from ftms.services.aircraft import Aircraft
from ftms.services.inputs import AircraftInput, build
from ftms.ui.context import AppContext
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.forms import FormDialog, NumberEdit, text_area
from ftms.ui.widgets.register import RegisterView


class AircraftView(RegisterView[Aircraft]):
    columns = ("Aircraft type", "Registration", "Serial number", "Maximum weight", "Fuel capacity")
    one, many = "aircraft", "aircraft"

    def load(self, include_retired: bool) -> list[Aircraft]:
        return self._context.aircraft.find(include_retired)

    def name(self, item: Aircraft) -> str:
        return item.name

    def cells(self, item: Aircraft) -> list[str]:
        units, content = _units(self._context), item.content

        def weight(value: float | None) -> str:
            return "" if value is None else format_quantity(value, Quantity.WEIGHT, units)

        return [
            content.aircraft_type,
            content.registration,
            content.serial_number,
            weight(content.max_weight_kg),
            weight(content.fuel_capacity_kg),
            content.notes,
        ]

    def open_form(self, item: Aircraft | None) -> None:
        if actor := ensure_actor(self._context, self):
            AircraftDialog(self._context, actor, item, self).exec()

    def set_active(self, item: Aircraft, active: bool, actor: Actor) -> None:
        self._context.aircraft.set_active(item.id, active, actor)


class AircraftDialog(FormDialog):
    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        aircraft: Aircraft | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Edit aircraft" if aircraft else "New aircraft", "Save", parent)
        self._context, self._actor, self._aircraft = context, actor, aircraft
        self.saved_id: int | None = None
        content, units = aircraft.content if aircraft else None, _units(context)
        self.type = QLineEdit(content.aircraft_type if content else "")
        self.registration = QLineEdit(content.registration if content else "")
        self.registration.setPlaceholderText("Or tail number")
        self.serial = QLineEdit(content.serial_number if content else "")
        self.weight = NumberEdit(content.max_weight_kg if content else None, Quantity.WEIGHT, units)
        self.fuel = NumberEdit(
            content.fuel_capacity_kg if content else None, Quantity.WEIGHT, units
        )
        self.notes = text_area(content.notes if content else "")
        unit = unit_label(Quantity.WEIGHT, units)
        self.form.addRow("Aircraft type", self.type)
        self.form.addRow("Registration", self.registration)
        self.form.addRow("Serial number", self.serial)
        self.form.addRow(f"Maximum takeoff weight ({unit})", self.weight)
        self.form.addRow(f"Fuel capacity ({unit})", self.fuel)
        self.form.addRow("Notes", self.notes)

    def save(self) -> bool:
        content = build(
            AircraftInput,
            aircraft_type=self.type.text(),
            registration=self.registration.text(),
            serial_number=self.serial.text(),
            max_weight_kg=self.weight.value(),
            fuel_capacity_kg=self.fuel.value(),
            notes=self.notes.toPlainText(),
        )
        if self._aircraft is None:
            self.saved_id = self._context.aircraft.create(content, self._actor)
        else:
            self.saved_id = self._aircraft.id
            self._context.aircraft.update(self._aircraft.id, content, self._actor)
        self._context.refresh()
        return True


def _units(context: AppContext) -> UnitSystem:
    """The aircraft list has no units of its own, so it follows the open program."""
    return context.program.details.unit_system if context.program else UnitSystem.SI
