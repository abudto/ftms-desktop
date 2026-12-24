import os
import subprocess
import sys
import time

_START = """
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from ftms.services.container import open_services
from ftms.ui.context import AppContext
from ftms.ui.main_window import MainWindow
from ftms.ui.theme import apply_theme

app = QApplication([])
apply_theme(app)
window = MainWindow(AppContext(open_services(Path(sys.argv[1]))))
window.show()
app.processEvents()
assert window.isVisible()
"""


def test_SRS_NFR_003_app_starts_in_under_5_seconds(tmp_path):
    """A new process, with imports and with creating both databases."""
    start = time.perf_counter()
    environment = os.environ | {"QT_QPA_PLATFORM": "offscreen"}
    subprocess.run([sys.executable, "-c", _START, str(tmp_path)], check=True, env=environment)
    assert time.perf_counter() - start < 5
