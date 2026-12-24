"""Backup of the program database to a single file (SRS-DATA-006)."""

import sqlite3
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from ftms.domain.errors import ValidationError


class BackupService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def write(self, path: Path) -> None:
        """Copy the database, also while it is in use. An older backup is only replaced
        when the new one is complete."""
        if path.exists() and self._is_live(path):
            raise ValidationError("Choose another file. This is the database in use.")
        temporary = path.with_name(path.name + ".part")
        temporary.unlink(missing_ok=True)
        with self._sessions() as session:
            source = session.connection().connection.driver_connection
            assert isinstance(source, sqlite3.Connection)
            target = sqlite3.connect(temporary)
            try:
                source.backup(target)
            finally:
                target.close()
        temporary.replace(path)

    def _is_live(self, path: Path) -> bool:
        with self._sessions() as session:
            name = session.get_bind().engine.url.database
        return name is not None and Path(name).exists() and Path(name).samefile(path)
