"""Building blocks for data entry dialogs."""

from collections.abc import Iterable
from enum import StrEnum

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.units import Quantity, UnitSystem, from_si, to_si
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
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)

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
        layout.addWidget(scroll, stretch=1)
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
        self._original = value
        self._quantity = quantity
        self._units = units
        if value is not None:
            shown = value if quantity is None else from_si(value, quantity, units)
            decimals = 4 if quantity is None else 2
            self.setText(f"{shown:.{decimals}f}".rstrip("0").rstrip("."))
        self._original_text = self.text()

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
