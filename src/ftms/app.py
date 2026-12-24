"""Application start-up."""

import sys

from PySide6.QtWidgets import QApplication

from ftms.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("FTMS")
    window = MainWindow()
    window.show()
    return app.exec()
