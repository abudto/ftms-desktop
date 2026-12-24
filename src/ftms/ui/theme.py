"""The look of the app: one light theme on every system, plus status and risk colours.

A colour always comes with its text, never alone (SDD section 9).
"""

from html import escape
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidgetItem

from ftms.domain.risk import RiskLevel
from ftms.domain.statuses import (
    FlightStatus,
    FthaStatus,
    PointResult,
    RequirementStatus,
    TestPointStatus,
)

_ASSETS = Path(__file__).parent / "assets"


class Colours(NamedTuple):
    background: str
    text: str


_GREY = Colours("#ECEFF1", "#455A64")
_BLUE = Colours("#E8EAF6", "#303F9F")
_AMBER = Colours("#FFF3E0", "#A84300")
_RED = Colours("#FCEBEB", "#A32D2D")
_GREEN = Colours("#EAF3DE", "#33691E")
_PURPLE = Colours("#F3E5F5", "#7B1FA2")

STATUS_COLOURS: dict[RequirementStatus, Colours] = {
    RequirementStatus.SUBMITTED: _BLUE,
    RequirementStatus.UNDER_REVIEW: _AMBER,
    RequirementStatus.RETURNED: _RED,
    RequirementStatus.ACCEPTED: _GREEN,
    RequirementStatus.PLANNED: _GREY,
    RequirementStatus.SATISFIED: _GREEN,
}
POINT_COLOURS: dict[TestPointStatus, Colours] = {
    TestPointStatus.PLANNED: _GREY,
    TestPointStatus.READY: _BLUE,
    TestPointStatus.SCHEDULED: _AMBER,
    TestPointStatus.FLOWN: _PURPLE,
    TestPointStatus.CLEARED: _GREEN,
}
FTHA_COLOURS: dict[FthaStatus, Colours] = {
    FthaStatus.DRAFT: _GREY,
    FthaStatus.SUBMITTED: _BLUE,
    FthaStatus.APPROVED: _GREEN,
    FthaStatus.REJECTED: _RED,
}
FLIGHT_COLOURS: dict[FlightStatus, Colours] = {
    FlightStatus.PLANNED: _GREY,
    FlightStatus.CLOSED: _GREEN,
}
RESULT_COLOURS: dict[PointResult, Colours] = {
    PointResult.GOOD: _GREEN,
    PointResult.REPEAT: _AMBER,
    PointResult.ABORT: _RED,
    PointResult.NO_TEST: _GREY,
}
APPROVED_COLOURS = _GREEN
NOT_APPROVED_COLOURS = _AMBER
RISK_COLOURS: dict[RiskLevel, Colours] = {
    RiskLevel.LOW: _GREEN,
    RiskLevel.MEDIUM: _AMBER,
    RiskLevel.HIGH: _RED,
}

_STYLE = """
QFrame#header { background: white; border: none; border-bottom: 1px solid #DDE1E6; }
QLabel#appName { font-size: 16px; font-weight: bold; color: #0B2E52; }
QLabel#path { color: #4B5563; }
QLabel#title { font-size: 20px; font-weight: bold; }
QLabel#section { color: #5B6470; font-weight: bold; }
QLabel#notice { font-weight: bold; }

QListWidget#navigation { background: white; border: none; border-right: 1px solid #DDE1E6; }
QListWidget#navigation::item { padding: 9px 14px; }
QListWidget#navigation::item:disabled {
    color: #5B6470; font-size: 11px; font-weight: bold; padding: 12px 14px 3px 10px;
}
QListWidget#navigation::item:selected {
    background: #E3EEF9; color: #15548F; border-left: 3px solid #1F6FBF;
}

QPushButton {
    background: white; border: 1px solid #C3C9D1; border-radius: 5px; padding: 6px 14px;
}
QPushButton:hover { background: #EEF2F6; }
QPushButton:focus { border-color: #1F6FBF; }
QPushButton:disabled { color: #8A929C; background: #F3F4F6; }
QPushButton[primary="true"] { background: #1F6FBF; border-color: #1F6FBF; color: white; }
QPushButton[primary="true"]:hover { background: #195B9D; }
QPushButton[primary="true"]:disabled { background: #B9CDE2; border-color: #B9CDE2; }
QPushButton[tile="true"] {
    text-align: left; font-weight: bold; padding: 14px 16px; border-color: #DDE1E6;
}
QPushButton[tile="true"]:hover { border-color: #1F6FBF; background: white; }

QFrame[count="true"] { border: 1px solid #DDE1E6; border-radius: 7px; }
QFrame[count="true"] QLabel { border: none; }
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#F3F4F6"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#CFE3F7"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111827"))
    app.setPalette(palette)
    app.setStyleSheet(_STYLE)


def app_icon() -> QIcon:
    """The icon for windows and for the Dock or taskbar (SRS-NFR-008)."""
    return QIcon(str(_ASSETS / "icon.png"))


def make_primary(button: QPushButton) -> None:
    """Mark the main action of a screen or form."""
    button.setProperty("primary", True)


def coloured_item(text: str, colours: Colours) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setBackground(QBrush(QColor(colours.background)))
    item.setForeground(QBrush(QColor(colours.text)))
    return item


def badge_html(text: str, colours: Colours) -> str:
    return (
        f"<span style='background-color: {colours.background}; color: {colours.text};"
        f" font-weight: bold;'>&nbsp;{escape(text)}&nbsp;</span>"
    )
