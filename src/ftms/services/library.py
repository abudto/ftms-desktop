"""The hazard library. For now it holds the list of test techniques (SRS-TP-004)."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.library_models import TechniqueRow


@dataclass(frozen=True)
class Technique:
    code: str
    name: str


class LibraryService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def techniques(self) -> list[Technique]:
        with self._sessions() as session:
            rows = session.scalars(select(TechniqueRow).order_by(TechniqueRow.name))
            return [Technique(row.code, row.name) for row in rows]
