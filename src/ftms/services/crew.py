"""The crew list: pilots and flight test engineers (SRS section 3.13)."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.crew_models import CrewRow
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor, CrewFunction
from ftms.services import audit
from ftms.services.inputs import CrewInput


@dataclass(frozen=True)
class CrewMember:
    id: int
    content: CrewInput
    active: bool


class CrewService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def find(self, include_retired: bool = False) -> list[CrewMember]:
        query = select(CrewRow).order_by(CrewRow.name)
        if not include_retired:
            query = query.where(CrewRow.active)
        with self._sessions() as session:
            return [
                CrewMember(row.id, CrewInput.model_validate(row), row.active)
                for row in session.scalars(query)
            ]

    def names(self, function: CrewFunction) -> list[str]:
        """Who can be picked for a flight in this function (SRS-CREW-003)."""
        return [item.content.name for item in self.find() if item.content.function is function]

    def create(self, content: CrewInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            _check_unique(session, content.name)
            row = CrewRow(**content.model_dump(), active=True, **audit.created(actor))
            session.add(row)
            session.flush()
            return row.id

    def update(self, member_id: int, content: CrewInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _row(session, member_id)
            if content.name != row.name:
                _check_unique(session, content.name)
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def set_active(self, member_id: int, active: bool, actor: Actor) -> None:
        """Retire or restore a crew member (SRS-CREW-005)."""
        with self._sessions.begin() as session:
            row = _row(session, member_id)
            row.active = active
            audit.mark_updated(row, actor)


def _row(session: Session, member_id: int) -> CrewRow:
    row = session.get(CrewRow, member_id)
    if row is None:
        raise NotFoundError("This crew member does not exist.")
    return row


def _check_unique(session: Session, name: str) -> None:
    if session.scalar(select(CrewRow.id).where(CrewRow.name == name)) is not None:
        raise ValidationError(f"{name} is already in the crew list.")
