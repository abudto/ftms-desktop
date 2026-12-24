"""Main window: workflow navigation on the left, the selected screen on the right."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# In workflow order (SDD section 9).
SCREENS = (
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
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("FTMS: Flight Test Management System")
        self.resize(1200, 720)

        self.program_label = QLabel("Program: none open")
        self.user_label = QLabel("Acting as: not set")
        header = QHBoxLayout()
        header.addWidget(self.program_label)
        header.addStretch()
        header.addWidget(self.user_label)

        self.navigation = QListWidget()
        self.navigation.setFixedWidth(180)
        self.pages = QStackedWidget()
        for name in SCREENS:
            self.navigation.addItem(name)
            self.pages.addWidget(_placeholder(name))
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.navigation.setCurrentRow(0)

        body = QHBoxLayout()
        body.addWidget(self.navigation)
        body.addWidget(self.pages, stretch=1)

        layout = QVBoxLayout()
        layout.addLayout(header)
        layout.addLayout(body, stretch=1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)


def _placeholder(name: str) -> QLabel:
    label = QLabel(f"{name}\n\nThis screen is not built yet.")
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label
