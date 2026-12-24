"""The aircraft list, shared by all programs (SRS section 3.12)."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import AircraftRow, FlightRow
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.statuses import FlightStatus
from ftms.services import audit
from ftms.services.inputs import AircraftInput

_IDENTITY = ("aircraft_type", "registration", "serial_number")


@dataclass(frozen=True)
class Aircraft:
    id: int
    content: AircraftInput
    active: bool

    @property
    def name(self) -> str:
        return f"{self.content.aircraft_type}, {self.content.registration}"


class AircraftService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def find(self, include_retired: bool = False) -> list[Aircraft]:
        query = select(AircraftRow).order_by(AircraftRow.aircraft_type, AircraftRow.registration)
        if not include_retired:
            query = query.where(AircraftRow.active)
        with self._sessions() as session:
            return [aircraft_from_row(row) for row in session.scalars(query)]

    def create(self, content: AircraftInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            _check_unique(session, content)
            row = AircraftRow(**content.model_dump(), active=True, **audit.created(actor))
            session.add(row)
            session.flush()
            return row.id

    def update(self, aircraft_id: int, content: AircraftInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _row(session, aircraft_id)
            if any(getattr(content, name) != getattr(row, name) for name in _IDENTITY):
                if _has_flown(session, aircraft_id):
                    raise ValidationError(
                        "This aircraft is in a closed flight, so its type, registration and "
                        "serial number cannot change. Add a new aircraft instead."
                    )
                _check_unique(session, content, aircraft_id)
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def set_active(self, aircraft_id: int, active: bool, actor: Actor) -> None:
        """Retire or restore an aircraft (SRS-AC-004)."""
        with self._sessions.begin() as session:
            row = _row(session, aircraft_id)
            row.active = active
            audit.mark_updated(row, actor)


def aircraft_from_row(row: AircraftRow) -> Aircraft:
    return Aircraft(row.id, AircraftInput.model_validate(row), row.active)


def fleet_text(aircraft: Sequence[Aircraft]) -> str:
    """All aircraft in one line, by type: "DX-1 (SN 001, SN 002)"."""
    by_type: dict[str, list[str]] = {}
    for item in aircraft:
        by_type.setdefault(item.content.aircraft_type, []).append(item.content.registration)
    return "; ".join(f"{name} ({', '.join(items)})" for name, items in by_type.items())


def _row(session: Session, aircraft_id: int) -> AircraftRow:
    row = session.get(AircraftRow, aircraft_id)
    if row is None:
        raise NotFoundError("This aircraft does not exist.")
    return row


def _has_flown(session: Session, aircraft_id: int) -> bool:
    query = select(FlightRow.id).where(
        FlightRow.aircraft_id == aircraft_id, FlightRow.status == FlightStatus.CLOSED
    )
    return session.scalar(query.limit(1)) is not None


def _check_unique(session: Session, content: AircraftInput, own_id: int | None = None) -> None:
    found = session.scalar(
        select(AircraftRow.id).where(
            AircraftRow.aircraft_type == content.aircraft_type,
            AircraftRow.registration == content.registration,
        )
    )
    if found is not None and found != own_id:
        raise ValidationError(
            f"{content.aircraft_type}, {content.registration} is already in the list."
        )
