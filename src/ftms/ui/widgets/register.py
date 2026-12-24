"""A screen for a shared list, such as aircraft or crew: add, edit, retire and restore."""

from typing import Protocol

from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.errors import FtmsError
from ftms.domain.people import Actor
from ftms.ui.context import AppContext
from ftms.ui.theme import make_primary
from ftms.ui.widgets.actor_dialog import ensure_actor
from ftms.ui.widgets.records import record_table


class Record(Protocol):
    @property
    def id(self) -> int: ...
    @property
    def active(self) -> bool: ...


class RegisterView[T: Record](QWidget):
    columns: tuple[str, ...]  # without the notes, which every list has last
    one: str
    many: str

    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self._items: list[T] = []
        self.show_retired = QCheckBox(f"Show retired {self.many}")
        self.show_retired.toggled.connect(self.refresh)
        self.new_button = QPushButton(f"New {self.one}…")
        make_primary(self.new_button)
        self.new_button.clicked.connect(lambda: self.open_form(None))
        top = QHBoxLayout()
        top.addWidget(self.show_retired)
        top.addStretch()
        top.addWidget(self.new_button)

        self.table = record_table([*self.columns, "Notes"], stretch=len(self.columns))
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(self._edit)
        self.active_button = QPushButton("Retire…")
        self.active_button.clicked.connect(self._change_active)
        self.edit_button = QPushButton("Edit…")
        self.edit_button.clicked.connect(self._edit)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.active_button)
        actions.addWidget(self.edit_button)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, stretch=1)
        layout.addLayout(actions)
        context.changed.connect(self.refresh)
        self.refresh()

    def load(self, include_retired: bool) -> list[T]:
        raise NotImplementedError

    def name(self, item: T) -> str:
        raise NotImplementedError

    def cells(self, item: T) -> list[str]:
        """The texts of a row, with the notes last."""
        raise NotImplementedError

    def open_form(self, item: T | None) -> None:
        raise NotImplementedError

    def set_active(self, item: T, active: bool, actor: Actor) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        selected = self.selected()
        self._items = self.load(self.show_retired.isChecked())
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._items))
        for row, item in enumerate(self._items):
            cells = self.cells(item)
            if not item.active:
                cells[0] += " (retired)"
            for column, text in enumerate(cells):
                self.table.setItem(row, column, QTableWidgetItem(text.replace("\n", " ")))
            if selected is not None and item.id == selected.id:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self._update_buttons()

    def selected(self) -> T | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._items):
            return None
        return self._items[rows[0].row()]

    def _update_buttons(self) -> None:
        item = self.selected()
        self.edit_button.setEnabled(item is not None)
        self.active_button.setEnabled(item is not None)
        self.active_button.setText("Restore" if item and not item.active else "Retire…")

    def _edit(self) -> None:
        item = self.selected()
        if item is not None:
            self.open_form(item)

    def _change_active(self) -> None:
        item = self.selected()
        if item is None or not (actor := ensure_actor(self._context, self)):
            return
        if item.active:
            question = f"Retire {self.name(item)}? It is no longer offered, but stays stored."
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, f"Retire {self.one}", question) != yes:
                return
        try:
            self.set_active(item, not item.active, actor)
        except FtmsError as error:
            QMessageBox.warning(self, self.name(item), str(error))
        self._context.refresh()
