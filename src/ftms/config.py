"""Where FTMS keeps its files."""

from pathlib import Path

from platformdirs import user_data_path

PROGRAM_DATABASE = "ftms.db"
LIBRARY_DATABASE = "hazard_library.db"
CREW_DATABASE = "crew.db"
LOG_FILE = "ftms.log"


def data_folder() -> Path:
    """The user's application-data folder for FTMS, created on first use."""
    return user_data_path("FTMS", appauthor=False, ensure_exists=True)
