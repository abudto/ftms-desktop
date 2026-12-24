"""Main window: workflow navigation on the left, the selected screen on the right."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ftms.ui.context import AppContext
from ftms.ui.views.cards_view import CardsView
from ftms.ui.views.flight_log_view import FlightLogView
from ftms.ui.views.hazard_view import HazardView
from ftms.ui.views.library_view import LibraryView
from ftms.ui.views.overview_view import OverviewView
from ftms.ui.views.program_view import ProgramView
from ftms.ui.views.reports_view import ReportsView
from ftms.ui.views.requirements_view import RequirementsView
from ftms.ui.views.sequence_view import SequenceView
from ftms.ui.views.test_points_view import PointsView
from ftms.ui.widgets.actor_dialog import ActorDialog

# In workflow order (SDD section 9).
SCREENS = (
    "Overview",
    "Program",
    "Requirements",
    "Test points",
    "Hazard analysis",
    "Hazard library",
    "Test cards",
    "Sequence",
    "Flight log",
    "Reports",
)


class MainWindow(QMainWindow):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self._context = context
        self.setWindowTitle("FTMS: Flight Test Management System")
        self.resize(1200, 720)

        app_name = QLabel("FTMS")
        app_name.setObjectName("appName")
        self.path_label = QLabel()
        self.path_label.setObjectName("path")
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.user_label = QLabel()
        self.user_label.setTextFormat(Qt.TextFormat.PlainText)
        self.user_button = QPushButton("Change…")
        self.user_button.clicked.connect(self._choose_actor)
        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 8, 16, 8)
        header_layout.setSpacing(14)
        header_layout.addWidget(app_name)
        header_layout.addWidget(self.path_label)
        header_layout.addStretch()
        header_layout.addWidget(self.user_label)
        header_layout.addWidget(self.user_button)

        built: dict[str, QWidget] = {
            "Program": ProgramView(context),
            "Requirements": RequirementsView(context),
            "Test points": PointsView(context),
            "Hazard analysis": HazardView(context),
            "Hazard library": LibraryView(context),
            "Test cards": CardsView(context),
            "Sequence": SequenceView(context),
            "Flight log": FlightLogView(context),
            "Reports": ReportsView(context),
        }
        steps = SCREENS[1:]
        overview = OverviewView(context, steps, [name for name in steps if name not in built])
        overview.open_screen.connect(self.open_screen)
        built["Overview"] = overview

        self.navigation = QListWidget()
        self.navigation.setObjectName("navigation")
        self.navigation.setFixedWidth(180)
        self.pages = QStackedWidget()
        self.pages.setContentsMargins(12, 8, 12, 8)
        for name in SCREENS:
            self.navigation.addItem(name)
            self.pages.addWidget(built.get(name) or _placeholder(name))
        self.navigation.currentRowChanged.connect(self._show_page)

        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self.navigation)
        body.addWidget(self.pages, stretch=1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addLayout(body, stretch=1)
        self.setCentralWidget(central)

        context.changed.connect(self._update_header)
        self.open_screen("Overview")

    def open_screen(self, name: str) -> None:
        self.navigation.setCurrentRow(SCREENS.index(name))

    def _show_page(self, row: int) -> None:
        self.pages.setCurrentIndex(row)
        self._update_header()

    def _update_header(self) -> None:
        program, actor = self._context.program, self._context.actor
        name = program.details.name if program else "No program open"
        archived = " (archived)" if program and program.archived else ""
        screen = SCREENS[self.navigation.currentRow()]
        self.path_label.setText(f"{name}{archived}  ›  {screen}")
        self.user_label.setText(f"Acting as: {actor or 'not set'}")

    def _choose_actor(self) -> None:
        ActorDialog(self._context, self).exec()


def _placeholder(name: str) -> QLabel:
    label = QLabel(f"{name}\n\nThis screen is not built yet.")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label
