"""Opens the databases and brings their tables up to date."""

from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, StaticPool, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

_PROGRAM_MIGRATIONS = Path(__file__).parent / "migrations"
_LIBRARY_MIGRATIONS = Path(__file__).parent / "library_migrations"
_CREW_MIGRATIONS = Path(__file__).parent / "crew_migrations"


def open_program_database(path: Path | None = None) -> sessionmaker[Session]:
    """Open ftms.db at this path. Without a path, use a temporary database in memory."""
    return _open(path, _PROGRAM_MIGRATIONS)


def open_library_database(path: Path | None = None) -> sessionmaker[Session]:
    """Open hazard_library.db at this path. Without a path, use one in memory."""
    return _open(path, _LIBRARY_MIGRATIONS)


def open_crew_database(path: Path | None = None) -> sessionmaker[Session]:
    """Open crew.db at this path. Without a path, use one in memory."""
    return _open(path, _CREW_MIGRATIONS)


def _open(path: Path | None, migrations: Path) -> sessionmaker[Session]:
    if path is None:
        engine = create_engine("sqlite://", poolclass=StaticPool)
    else:
        engine = create_engine(URL.create("sqlite", database=str(path)))
    event.listen(engine, "connect", _enforce_foreign_keys)
    _migrate(engine, migrations)
    return sessionmaker(engine)


def _enforce_foreign_keys(connection: Any, _record: Any) -> None:
    connection.execute("PRAGMA foreign_keys = ON")


def _migrate(engine: Engine, migrations: Path) -> None:
    config = Config()
    # Alembic treats % as special, and a folder name may contain one.
    config.set_main_option("script_location", str(migrations).replace("%", "%%"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
