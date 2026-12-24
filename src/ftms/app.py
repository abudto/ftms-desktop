"""Application start-up."""

import logging
import sys
from types import TracebackType

from PySide6.QtWidgets import QApplication, QMessageBox

from ftms.config import LOG_FILE, data_folder
from ftms.services.container import open_services
from ftms.ui.context import AppContext
from ftms.ui.main_window import MainWindow
from ftms.ui.theme import app_icon, apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("FTMS")
    apply_theme(app)
    app.setWindowIcon(app_icon())
    folder = data_folder()
    logging.basicConfig(filename=folder / LOG_FILE, format="%(asctime)s %(levelname)s %(message)s")
    sys.excepthook = _report_unexpected_error

    window = MainWindow(AppContext(open_services(folder)))
    window.show()
    return app.exec()


def _report_unexpected_error(
    kind: type[BaseException], error: BaseException, trace: TracebackType | None
) -> None:
    """Log a crash and tell the user (SDD section 11)."""
    logging.error("Unexpected error", exc_info=(kind, error, trace))
    QMessageBox.critical(
        None, "FTMS", f"Something went wrong. The details are in {data_folder() / LOG_FILE}."
    )
