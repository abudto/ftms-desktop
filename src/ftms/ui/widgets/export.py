"""Save a document where the user wants it, and open it."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from ftms.domain.errors import FtmsError


def save_document(
    parent: QWidget, title: str, suggested: str, kind: str, write: Callable[[Path], None]
) -> Path | None:
    """Ask for a file, write it, and open it. `kind` is a file type such as "PDF (*.pdf)"."""
    safe = "".join(char if char.isalnum() or char in " -_." else "-" for char in suggested)
    chosen, _ = QFileDialog.getSaveFileName(parent, title, str(Path.home() / safe), kind)
    if not chosen:
        return None
    path = Path(chosen)
    try:
        write(path)
    except FtmsError as error:
        QMessageBox.warning(parent, title, str(error))
        return None
    except OSError as error:
        QMessageBox.warning(parent, title, f"The file could not be saved: {error.strerror}.")
        return None
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    return path
