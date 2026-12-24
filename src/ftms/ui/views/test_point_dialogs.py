"""Forms of the Test points screen: one point, or a grid of points."""

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QTableWidgetItem,
    QWidget,
)

from ftms.domain.errors import ValidationError
from ftms.domain.people import Actor
from ftms.domain.requirements import SpeedType
from ftms.domain.test_points import CgLabel, WeightLabel
from ftms.domain.units import Quantity, format_quantity, to_si, unit_label
from ftms.services.inputs import PointInput, build
from ftms.services.limits import format_speed
from ftms.services.programs import Program
from ftms.services.requirements import Requirement
from ftms.services.test_points import Point, grid, prefill
from ftms.ui.context import AppContext
from ftms.ui.widgets.forms import (
    FormDialog,
    NumberEdit,
    choice,
    configuration_choice,
    row_of,
    text_area,
)
from ftms.ui.widgets.records import range_text, record_table


class _PointForm(FormDialog):
    """The fields a single point and a grid share.

    Selecting one requirement fills in its values. Fields the user changed are left alone.
    """

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        title: str,
        save_text: str,
        old: PointInput | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, save_text, parent)
        self._context, self._actor, self._program = context, actor, program
        self._units = program.details.unit_system
        self._filled: dict[str, object] = {}
        weight = Quantity.WEIGHT

        linked = old.requirement_ids if old else ()
        offered = context.requirements.plannable(program.id)
        offered += [context.requirements.get(i) for i in linked if i not in {r.id for r in offered}]
        self._offered = {item.id: item for item in sorted(offered, key=lambda item: item.number)}
        self.requirements = QListWidget()
        self.requirements.setFixedHeight(84)
        for item in self._offered.values():
            entry = QListWidgetItem(f"{item.number}: {item.content.title}")
            entry.setData(Qt.ItemDataRole.UserRole, item.id)
            entry.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checked = item.id in linked
            entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.requirements.addItem(entry)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.PlainText)

        self.technique = QComboBox()
        for technique in context.library.techniques():
            self.technique.addItem(f"{technique.name} ({technique.code})", technique.code)
        self.technique.setPlaceholderText("Choose…")
        self.technique.setCurrentIndex(self.technique.findData(old.technique_code) if old else -1)
        self.title = QLineEdit(old.title if old else "")
        self.speed_type = choice(SpeedType, old.speed_type if old else SpeedType.KCAS)
        self.weight = NumberEdit(old.weight_kg if old else None, weight, self._units)
        self.weight_label = _label_choice(WeightLabel, old.weight_label if old else None)
        self.cg = NumberEdit(old.cg_pct_mac if old else None)
        self.cg_label = _label_choice(CgLabel, old.cg_label if old else None)
        self.configuration = configuration_choice(
            context.programs.configurations(program.id), old.configuration_id if old else None
        )
        self.runs = QSpinBox()
        self.runs.setRange(1, 99)
        self.runs.setValue(old.runs_required if old else 1)
        self.condition_ref = QLineEdit(old.condition_ref if old else "")
        self.condition_ref.setPlaceholderText("Optional, for example PEC-01")
        self.test_conditions = text_area(old.test_conditions if old else "")
        self.test_conditions.setFixedHeight(100)
        self.test_conditions.setPlaceholderText(
            "Optional, one per line, for example Power setting: Flight idle"
        )
        self.data_requirements = text_area(old.data_requirements if old else "")
        self.notes = text_area(old.notes if old else "")

        self.form.addRow("Requirements", self.requirements)
        self.form.addRow("", self.hint)
        self.form.addRow("Technique", self.technique)
        self.form.addRow("Title", self.title)
        self.form.addRow(QLabel("Test conditions: leave a field blank if it does not apply."))
        self._add_altitude_and_speed(old)
        self.form.addRow(
            f"Weight ({unit_label(weight, self._units)})", row_of([self.weight, self.weight_label])
        )
        self.form.addRow("CG (% MAC)", row_of([self.cg, self.cg_label]))
        self.form.addRow("Configuration", self.configuration)
        self.form.addRow("Condition ID", self.condition_ref)
        self.form.addRow("Other conditions", self.test_conditions)
        self.form.addRow("Good runs required", self.runs)
        self.form.addRow("Data requirements", self.data_requirements)
        self.form.addRow("Notes", self.notes)
        self._show_hint()
        self.requirements.itemChanged.connect(self._requirements_changed)

    def _add_altitude_and_speed(self, old: PointInput | None) -> None:
        raise NotImplementedError

    def checked_requirements(self) -> list[Requirement]:
        entries = [self.requirements.item(row) for row in range(self.requirements.count())]
        return [
            self._offered[entry.data(Qt.ItemDataRole.UserRole)]
            for entry in entries
            if entry.checkState() is Qt.CheckState.Checked
        ]

    def _requirements_changed(self) -> None:
        checked = self.checked_requirements()
        if len(checked) <= 1:
            self._fill(prefill(checked[0].content) if checked else {})
        self._show_hint()

    def _fill(self, values: dict[str, object]) -> None:
        old, self._filled = self._filled, values

        def untouched(name: str, current: object, blank: object) -> bool:
            return current == blank or current == old.get(name)

        if untouched("title", self.title.text(), ""):
            self.title.setText(str(values.get("title", "")))
        if untouched("data_requirements", self.data_requirements.toPlainText(), ""):
            self.data_requirements.setPlainText(str(values.get("data_requirements", "")))
        if untouched("configuration_id", self.configuration.currentData(), None):
            index = self.configuration.findData(values.get("configuration_id"))
            self.configuration.setCurrentIndex(max(index, 0))
        self.weight.offer(_number(values.get("weight_kg")))
        self.cg.offer(_number(values.get("cg_pct_mac")))

    def _show_hint(self) -> None:
        """The ranges the requirements ask for, because a point has single values."""
        lines = []
        for item in self.checked_requirements():
            content = item.content

            def altitude(value: float) -> str:
                return format_quantity(value, Quantity.ALTITUDE, self._units)

            def speed(value: float, kind: SpeedType = content.speed_type) -> str:
                return format_speed(value, kind)

            lines.append(
                f"{item.number} asks for altitude: "
                f"{range_text(content.alt_min_m, content.alt_max_m, altitude)}; "
                f"speed: {range_text(content.speed_min, content.speed_max, speed)}."
            )
        if not self._offered:
            lines = ["No requirement is accepted yet. Accept one on the Requirements screen first."]
        self.hint.setText("\n".join(lines) or "Select the requirements this point serves.")

    def _content(self, alt_m: float | str | None, speed: float | str | None) -> PointInput:
        return build(
            PointInput,
            requirement_ids=tuple(item.id for item in self.checked_requirements()),
            technique_code=self.technique.currentData() or "",
            title=self.title.text(),
            alt_m=alt_m,
            speed_type=self.speed_type.currentData(),
            speed=speed,
            weight_kg=self.weight.value(),
            weight_label=self.weight_label.currentData(),
            cg_pct_mac=self.cg.value(),
            cg_label=self.cg_label.currentData(),
            configuration_id=self.configuration.currentData(),
            condition_ref=self.condition_ref.text(),
            test_conditions=self.test_conditions.toPlainText(),
            data_requirements=self.data_requirements.toPlainText(),
            notes=self.notes.toPlainText(),
            runs_required=self.runs.value(),
        )


class PointDialog(_PointForm):
    """Creates a test point, or changes one. After Planned, only the notes can change."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        point: Point | None = None,
        parent: QWidget | None = None,
    ) -> None:
        title = f"Edit {point.number}" if point else "New test point"
        old = point.content if point else None
        super().__init__(context, actor, program, title, "Save", old, parent)
        self._point = point
        self._shown_warnings: list[str] = []
        if point is not None:
            self.technique.setEnabled(False)
            if point.locked:
                for field in self.findChildren(QWidget):
                    if isinstance(field, QLineEdit | QComboBox | QSpinBox | QListWidget):
                        field.setEnabled(False)
                self.data_requirements.setReadOnly(True)
                self.test_conditions.setReadOnly(True)
                self.show_message(f"{point.number} is {point.status}: only its notes can change.")
        self.resize(660, 700)

    def _add_altitude_and_speed(self, old: PointInput | None) -> None:
        altitude = Quantity.ALTITUDE
        self.altitude = NumberEdit(old.alt_m if old else None, altitude, self._units)
        self.speed = NumberEdit(old.speed if old else None)
        self.form.addRow(f"Altitude ({unit_label(altitude, self._units)})", self.altitude)
        self.form.addRow("Speed", row_of([self.speed, self.speed_type]))

    def _fill(self, values: dict[str, object]) -> None:
        super()._fill(values)
        self.altitude.offer(_number(values.get("alt_m")))
        if self.speed.offer(_number(values.get("speed"))) and "speed_type" in values:
            self.speed_type.setCurrentText(str(values["speed_type"]))

    def save(self) -> bool:
        content = self._content(self.altitude.value(), self.speed.value())
        points = self._context.points
        locked = self._point is not None and self._point.locked
        [warnings] = points.limit_warnings(self._program.id, [content])
        if warnings and not locked and warnings != self._shown_warnings:
            self._shown_warnings = warnings
            self.show_message("Outside the program limits:\n" + "\n".join(warnings))
            self.save_button.setText("Save anyway")
            return False
        if self._point is None:
            points.create(self._program.id, [content], self._actor)
        else:
            points.update(self._point.id, content, self._actor)
        self._context.refresh()
        return True


class GridDialog(_PointForm):
    """Creates one point for each altitude and speed, after a preview (SRS-TP-009)."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            context, actor, program, "New grid of test points", "Preview", parent=parent
        )
        self._previewed: list[PointInput] = []
        self.preview = record_table(["Altitude", "Speed", "Program limits"], stretch=2)
        self.preview.setFixedHeight(150)
        self.form.addRow("Preview", self.preview)
        self.form.setRowVisible(self.preview, False)
        self.resize(660, 760)

    def _add_altitude_and_speed(self, old: PointInput | None) -> None:
        self.altitudes, self.speeds = QLineEdit(), QLineEdit()
        self.altitudes.setPlaceholderText("Separate with spaces, for example 10000 20000 30000")
        self.speeds.setPlaceholderText("Separate with spaces, for example 200 250")
        unit = unit_label(Quantity.ALTITUDE, self._units)
        self.form.addRow(f"Altitudes ({unit})", self.altitudes)
        self.form.addRow("Speeds", row_of([self.speeds, self.speed_type]))

    def _fill(self, values: dict[str, object]) -> None:
        super()._fill(values)
        if "speed_type" in values and not self.speeds.text():
            self.speed_type.setCurrentText(str(values["speed_type"]))

    def save(self) -> bool:
        altitudes = [
            to_si(value, Quantity.ALTITUDE, self._units)
            for value in _numbers(self.altitudes, "Altitudes")
        ]
        speeds = _numbers(self.speeds, "Speeds")
        contents = grid(self._content(None, None), altitudes, speeds)
        if contents != self._previewed:
            self._show_preview(contents)
            return False
        self._context.points.create(self._program.id, contents, self._actor)
        self._context.refresh()
        return True

    def _show_preview(self, contents: list[PointInput]) -> None:
        all_warnings = self._context.points.limit_warnings(self._program.id, contents)
        self.preview.setRowCount(len(contents))
        for row, (item, warnings) in enumerate(zip(contents, all_warnings, strict=True)):
            assert item.alt_m is not None and item.speed is not None
            texts = [
                format_quantity(item.alt_m, Quantity.ALTITUDE, self._units),
                format_speed(item.speed, item.speed_type),
                " ".join(warnings) or "Inside",
            ]
            for column, text in enumerate(texts):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                self.preview.setItem(row, column, cell)
        self.form.setRowVisible(self.preview, True)
        self._previewed = contents
        outside = sum(1 for warnings in all_warnings if warnings)
        text = f"Nothing is saved yet. {len(contents)} points will be created"
        self.show_message(text + (f", {outside} outside the program limits." if outside else "."))
        self.save_button.setText(f"Create {len(contents)} points")
        self.scroll_area.ensureWidgetVisible(self.preview)


class PrerequisitesDialog(FormDialog):
    """The points that must be Cleared before this one is flown (SRS-SEQ-004)."""

    def __init__(
        self,
        context: AppContext,
        actor: Actor,
        program: Program,
        point: Point,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(f"Prerequisites of {point.number}", "Save", parent)
        self._context, self._actor, self._point = context, actor, point
        required = {item.id for item in context.flights.prerequisites(point.id)}
        self.points = QListWidget()
        self.points.setMinimumHeight(240)
        for item in context.points.find(program.id):
            if item.id == point.id:
                continue
            entry = QListWidgetItem(f"{item.number}: {item.content.title} ({item.status})")
            entry.setData(Qt.ItemDataRole.UserRole, item.id)
            entry.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checked = item.id in required
            entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.points.addItem(entry)
        self.form.addRow(QLabel("Tick the points that must be cleared first."))
        self.form.addRow(self.points)

    def save(self) -> bool:
        entries = [self.points.item(row) for row in range(self.points.count())]
        ids = [
            entry.data(Qt.ItemDataRole.UserRole)
            for entry in entries
            if entry.checkState() is Qt.CheckState.Checked
        ]
        self._context.flights.set_prerequisites(self._point.id, ids, self._actor)
        self._context.refresh()
        return True


def _label_choice(
    options: type[WeightLabel] | type[CgLabel], selected: WeightLabel | CgLabel | None
) -> QComboBox:
    box = QComboBox()
    box.addItem("No label", None)
    for option in options:
        box.addItem(option.value, option)
    if selected is not None:
        box.setCurrentText(selected.value)
    return box


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _numbers(field: QLineEdit, name: str) -> list[float]:
    texts: Sequence[str] = field.text().replace(";", " ").split()
    try:
        return [float(text) for text in texts]
    except ValueError:
        raise ValidationError(
            f"{name}: enter numbers separated by spaces, without thousands separators."
        ) from None
