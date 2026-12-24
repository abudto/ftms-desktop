"""Overview screen: counts, a way into each workflow step, latest activity (SRS-PRG-006)."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ftms.domain.statuses import FthaStatus, RequirementStatus, TestPointStatus
from ftms.services.audit import format_utc
from ftms.ui.context import AppContext
from ftms.ui.theme import (
    FTHA_COLOURS,
    POINT_COLOURS,
    STATUS_COLOURS,
    Colours,
    coloured_item,
    make_primary,
)

_TILES_PER_ROW = 3


class OverviewView(QWidget):
    open_screen = Signal(str)

    def __init__(
        self, context: AppContext, screens: Sequence[str], not_built: Sequence[str]
    ) -> None:
        super().__init__()
        self._context = context

        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle = QLabel()
        self.subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self.start_button = QPushButton("Go to the Program screen")
        make_primary(self.start_button)
        self.start_button.clicked.connect(lambda: self.open_screen.emit("Program"))

        self.total = _CountCard("Total", Colours("#FFFFFF", "#111827"))
        self.counts = {
            status: _CountCard(status.value, STATUS_COLOURS[status]) for status in RequirementStatus
        }
        counts_row = QHBoxLayout()
        for card in (self.total, *self.counts.values()):
            counts_row.addWidget(card)

        self.tiles: dict[str, QPushButton] = {}
        tiles = QGridLayout()
        for index, name in enumerate(screens):
            built = name not in not_built
            tile = QPushButton(name if built else f"{name} (not built yet)")
            tile.setProperty("tile", True)
            tile.setEnabled(built)
            tile.clicked.connect(lambda _=False, name=name: self.open_screen.emit(name))
            self.tiles[name] = tile
            tiles.addWidget(tile, index // _TILES_PER_ROW, index % _TILES_PER_ROW)

        self.activity = QTableWidget(0, 4)
        self.activity.setHorizontalHeaderLabels(["Time (UTC)", "Record", "New status", "By"])
        self.activity.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.activity.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.activity.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.activity.verticalHeader().hide()
        header = self.activity.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        self.content = QWidget()
        content = QVBoxLayout(self.content)
        content.setContentsMargins(0, 8, 0, 0)
        content.setSpacing(10)
        content.addWidget(_section("Requirements"))
        content.addLayout(counts_row)
        content.addWidget(_section("Workflow"))
        content.addLayout(tiles)
        content.addWidget(_section("Latest activity"))
        content.addWidget(self.activity, stretch=1)

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addWidget(self.start_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.content, stretch=1)
        layout.addStretch()

        context.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        program = self._context.program
        self.content.setVisible(program is not None)
        self.start_button.setVisible(program is None)
        if program is None:
            self.title.setText("Welcome to FTMS")
            self.subtitle.setText("Create or open a test program to start.")
            return
        details = program.details
        self.title.setText(details.name)
        archived = ", archived (read only)" if program.archived else ""
        self.subtitle.setText(f"{details.aircraft_type}, {details.aircraft_serial}{archived}")

        overview = self._context.overview.get(program.id)
        self.total.set_count(overview.requirement_total)
        for status, count in overview.requirement_counts.items():
            self.counts[status].set_count(count)
        self.activity.setRowCount(len(overview.latest))
        for row, item in enumerate(overview.latest):
            self.activity.setItem(row, 0, QTableWidgetItem(format_utc(item.timestamp)))
            self.activity.setItem(row, 1, QTableWidgetItem(item.subject))
            self.activity.setItem(row, 2, _status_item(item.status))
            self.activity.setItem(row, 3, QTableWidgetItem(item.user_name))


class _CountCard(QFrame):
    def __init__(self, label: str, colours: Colours) -> None:
        super().__init__()
        self.setProperty("count", True)
        self.setStyleSheet(f"background: {colours.background}; color: {colours.text};")
        self.number = QLabel("0")
        self.number.setStyleSheet("font-size: 22px; font-weight: bold;")
        layout = QVBoxLayout(self)
        layout.setSpacing(2)
        for item in (self.number, QLabel(label)):
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(item)

    def set_count(self, count: int) -> None:
        self.number.setText(str(count))


def _status_item(status: str) -> QTableWidgetItem:
    """Workflow statuses get their colour; "Active" and "Archived" stay plain."""
    if status in RequirementStatus:
        return coloured_item(status, STATUS_COLOURS[RequirementStatus(status)])
    if status in TestPointStatus:
        return coloured_item(status, POINT_COLOURS[TestPointStatus(status)])
    if status in FthaStatus:
        return coloured_item(status, FTHA_COLOURS[FthaStatus(status)])
    item = QTableWidgetItem(status)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _section(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("section")
    return label
