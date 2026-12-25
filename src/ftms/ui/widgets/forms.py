"""Building blocks for data entry dialogs."""

from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.units import Quantity, UnitSystem, from_si, to_si
from ftms.services.library import Technique
from ftms.services.programs import Configuration
from ftms.ui.theme import make_primary


class FormDialog(QDialog):
    """A form that stays open, with the message shown, until `save` succeeds."""

    def __init__(self, title: str, save_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)

        content = QWidget()
        self.form = QFormLayout(content)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setWidget(content)

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setStyleSheet("font-weight: bold;")
        self.message.hide()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save_button = QPushButton(save_text)
        self.save_button.setDefault(True)
        make_primary(self.save_button)
        buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.scroll_area, stretch=1)
        layout.addWidget(self.message)
        layout.addWidget(buttons)

    def save(self) -> bool:
        """Store the input. Return False to keep the form open without an error."""
        raise NotImplementedError

    def accept(self) -> None:
        try:
            saved = self.save()
        except FtmsError as error:
            self.show_message(str(error))
            return
        if saved:
            super().accept()

    def show_message(self, text: str) -> None:
        self.message.setText(text)
        self.message.show()


class NumberEdit(QLineEdit):
    """A number, shown in the program's units and read back in SI.

    An untouched field gives back exactly the value it was given, so opening and
    saving a form never changes a stored value through rounding.
    """

    def __init__(
        self,
        value: float | None = None,
        quantity: Quantity | None = None,
        units: UnitSystem = UnitSystem.SI,
    ) -> None:
        super().__init__()
        self._quantity = quantity
        self._units = units
        self._set(value)

    def _set(self, value: float | None) -> None:
        self._original = value
        text = ""
        if value is not None:
            quantity = self._quantity
            shown = value if quantity is None else from_si(value, quantity, self._units)
            decimals = 4 if quantity is None else 2
            text = f"{shown:.{decimals}f}".rstrip("0").rstrip(".")
        self.setText(text)
        self._original_text = text

    def offer(self, value: float | None) -> bool:
        """Use this value unless the user has typed one. Tells whether it was used."""
        if self.text().strip() not in ("", self._original_text):
            return False
        self._set(value)
        return True

    def value(self) -> float | str | None:
        """The SI value, None when empty, or the text itself when it is not a number."""
        text = self.text().strip()
        if text == self._original_text:
            return self._original
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            return text  # the service input check reports it by field name
        return number if self._quantity is None else to_si(number, self._quantity, self._units)


def text_area(text: str = "") -> QPlainTextEdit:
    area = QPlainTextEdit(text)
    area.setTabChangesFocus(True)
    area.setFixedHeight(64)
    return area


def choice(options: Iterable[StrEnum], selected: StrEnum | None = None) -> QComboBox:
    """A list of enum values. Nothing is selected unless a value is given."""
    box = QComboBox()
    for option in options:
        box.addItem(option.value, option)
    box.setPlaceholderText("Choose…")
    box.setCurrentIndex(-1 if selected is None else box.findText(selected.value))
    return box


def typed_choice(options: Iterable[str], selected: str = "", hint: str = "") -> QComboBox:
    """A list where the user can also type something new. Read it with `currentText`."""
    box = QComboBox()
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    box.addItems(list(options))
    box.setMinimumContentsLength(26)
    # Offer matches below the field, and leave what was typed as it is.
    if completer := box.completer():
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
    box.setCurrentIndex(-1)
    box.setEditText(selected)
    if field := box.lineEdit():
        field.setPlaceholderText(hint)
    return box


def technique_choice(techniques: Iterable[Technique], code: str = "") -> QComboBox:
    names = {item.code: item.name for item in techniques}
    hint = "Optional: choose or type"
    return typed_choice(names.values(), names.get(code, code), hint)


def configuration_choice(items: Iterable[Configuration], selected_id: int | None) -> QComboBox:
    box = QComboBox()
    box.addItem("Not specified", None)
    for item in items:
        box.addItem(item.name, item.id)
    if selected_id is not None:
        box.setCurrentIndex(box.findData(selected_id))
    return box


def crew_choice(
    names: Sequence[str], current: str, whose: str, optional: bool = False
) -> QComboBox:
    """Crew members to pick from. A name that is not in the crew list any more stays."""
    box = QComboBox()
    if optional:
        box.addItem("None", "")
    for name in dict.fromkeys([*names, *([current] if current else [])]):
        box.addItem(name, name)
    empty = not names and not current
    box.setPlaceholderText(f"Add {whose} on the Crew screen first" if empty else "Choose…")
    box.setCurrentIndex(box.findData(current))
    return box


def checklist(options: Iterable[tuple[Any, str]], selected: Sequence[Any]) -> QListWidget:
    """Values with their text and a check box each."""
    box = QListWidget()
    box.setFixedHeight(84)
    fill_checklist(box, options, selected)
    return box


def fill_checklist(
    box: QListWidget, options: Iterable[tuple[Any, str]], selected: Sequence[Any]
) -> None:
    box.clear()
    for value, text in options:
        entry = QListWidgetItem(text)
        entry.setData(Qt.ItemDataRole.UserRole, value)
        entry.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
        checked = value in selected
        entry.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        box.addItem(entry)


def checked_values(box: QListWidget) -> tuple[Any, ...]:
    entries = [box.item(row) for row in range(box.count())]
    return tuple(
        sorted(
            entry.data(Qt.ItemDataRole.UserRole)
            for entry in entries
            if entry.checkState() is Qt.CheckState.Checked
        )
    )


def row_of(widgets: Sequence[QWidget]) -> QHBoxLayout:
    """Widgets next to each other on one form row."""
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(widget)
    return row
