"""Test programs: details, configurations, limits, risk matrix and archiving."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import (
    AircraftRow,
    AuditRow,
    ConfigurationRow,
    FlightRow,
    ProgramAircraftRow,
    ProgramLimitsRow,
    ProgramRow,
    RiskMatrixCellRow,
)
from ftms.domain.errors import ArchivedProgramError, NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.risk import DEFAULT_RISK_MATRIX, Probability, RiskMatrix, Severity
from ftms.services import audit, coverage
from ftms.services.aircraft import Aircraft, aircraft_from_row
from ftms.services.inputs import ConfigurationInput, LimitsInput, ProgramInput
from ftms.services.limits import read_limits
from ftms.services.risk import read_risk_matrix, recalculate_open, risk_cells


@dataclass(frozen=True)
class Program:
    id: int
    details: ProgramInput
    aircraft: tuple[Aircraft, ...]
    archived: bool


@dataclass(frozen=True)
class Configuration:
    id: int
    name: str
    description: str


def writable_program(session: Session, program_id: int) -> ProgramRow:
    """The program row, or an error when it is missing or archived (SRS-PRG-004)."""
    row = session.get(ProgramRow, program_id)
    if row is None:
        raise NotFoundError("This program does not exist.")
    if row.archived:
        raise ArchivedProgramError(row.name)
    return row


class ProgramService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def all(self) -> list[Program]:
        """Active programs first, most recently changed at the top."""
        with self._sessions() as session:
            rows = session.scalars(
                select(ProgramRow).order_by(
                    ProgramRow.archived, ProgramRow.updated_at.desc(), ProgramRow.id.desc()
                )
            )
            return [_program(row) for row in rows]

    def get(self, program_id: int) -> Program:
        with self._sessions() as session:
            row = session.get(ProgramRow, program_id)
            if row is None:
                raise NotFoundError("This program does not exist.")
            return _program(row)

    def create(self, details: ProgramInput, actor: Actor) -> int:
        """Create a program with the default risk matrix, and return its ID."""
        with self._sessions.begin() as session:
            _check_program_name(session, details.name)
            row = ProgramRow(
                **details.model_dump(exclude={"aircraft_ids"}),
                archived=False,
                **audit.created(actor),
            )
            session.add(row)
            _set_aircraft(session, row, details.aircraft_ids, actor)
            session.flush()
            session.add(ProgramLimitsRow(program_id=row.id, **audit.created(actor)))
            for (severity, probability), level in DEFAULT_RISK_MATRIX.items():
                session.add(
                    RiskMatrixCellRow(
                        program_id=row.id,
                        severity=int(severity),
                        probability=probability.value,
                        risk_level=int(level),
                        **audit.created(actor),
                    )
                )
            audit.record_status(session, "program", row.id, None, "Active", actor)
            return row.id

    def update(self, program_id: int, details: ProgramInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = writable_program(session, program_id)
            if details.name != row.name:
                _check_program_name(session, details.name)
            _set_aircraft(session, row, details.aircraft_ids, actor)
            for name, value in details.model_dump(exclude={"aircraft_ids"}).items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def archive(self, program_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = writable_program(session, program_id)
            row.archived = True
            audit.mark_updated(row, actor)
            audit.record_status(session, "program", row.id, "Active", "Archived", actor)

    def configurations(self, program_id: int) -> list[Configuration]:
        with self._sessions() as session:
            rows = session.scalars(
                select(ConfigurationRow)
                .where(ConfigurationRow.program_id == program_id)
                .order_by(ConfigurationRow.id)
            )
            return [Configuration(row.id, row.name, row.description) for row in rows]

    def add_configuration(self, program_id: int, data: ConfigurationInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            _check_configuration_name(session, program_id, data.name)
            row = ConfigurationRow(
                program_id=program_id, **data.model_dump(), **audit.created(actor)
            )
            session.add(row)
            session.flush()
            return row.id

    def update_configuration(
        self, configuration_id: int, data: ConfigurationInput, actor: Actor
    ) -> None:
        with self._sessions.begin() as session:
            row = session.get(ConfigurationRow, configuration_id)
            if row is None:
                raise NotFoundError("This configuration does not exist.")
            writable_program(session, row.program_id)
            lock = coverage.configuration_lock(session, configuration_id)
            if lock is not None:
                raise ValidationError(
                    f"{row.name} is used in {coverage.tha_number(lock)}, which is {lock.status}. "
                    "Add a new configuration instead."
                )
            if data.name != row.name:
                _check_configuration_name(session, row.program_id, data.name)
            row.name, row.description = data.name, data.description
            audit.mark_updated(row, actor)

    def limits(self, program_id: int) -> LimitsInput:
        with self._sessions() as session:
            return read_limits(session, program_id)

    def set_limits(self, program_id: int, limits: LimitsInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            row = session.get_one(ProgramLimitsRow, program_id)
            for name, value in limits.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def risk_matrix(self, program_id: int) -> RiskMatrix:
        with self._sessions() as session:
            return read_risk_matrix(session, program_id)

    def set_risk_matrix(self, program_id: int, matrix: RiskMatrix, actor: Actor) -> None:
        if matrix.keys() != DEFAULT_RISK_MATRIX.keys():
            raise ValidationError("The risk matrix needs a level in every cell.")
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            for row in risk_cells(session, program_id):
                level = int(matrix[Severity(row.severity), Probability(row.probability)])
                if row.risk_level != level:
                    row.risk_level = level
                    audit.mark_updated(row, actor)
            session.flush()
            recalculate_open(session, program_id)

    def known_names(self) -> list[str]:
        """Names already used in this database, for the "acting as" list (SRS 2.2)."""
        with self._sessions() as session:
            return [*session.scalars(select(AuditRow.user_name).distinct().order_by("user_name"))]


def _program(row: ProgramRow) -> Program:
    aircraft = tuple(aircraft_from_row(link.aircraft) for link in row.aircraft_links)
    return Program(row.id, ProgramInput.model_validate(row), aircraft, row.archived)


def _set_aircraft(
    session: Session, row: ProgramRow, aircraft_ids: tuple[int, ...], actor: Actor
) -> None:
    """Link the program to these aircraft (SRS-AC-002)."""
    old = {link.aircraft_id: link for link in row.aircraft_links}
    for aircraft_id, link in old.items():
        if aircraft_id not in aircraft_ids:
            flight = session.scalar(
                select(FlightRow.flight_number).where(
                    FlightRow.program_id == row.id, FlightRow.aircraft_id == aircraft_id
                )
            )
            if flight is not None:
                raise ValidationError(
                    f"{link.aircraft.registration} is used in flight {flight}, "
                    "so it cannot be removed from the program."
                )
            row.aircraft_links.remove(link)
    for aircraft_id in dict.fromkeys(aircraft_ids):
        if aircraft_id not in old:
            aircraft = session.get(AircraftRow, aircraft_id)
            if aircraft is None or not aircraft.active:
                raise ValidationError("Choose aircraft that are in the aircraft list.")
            row.aircraft_links.append(
                ProgramAircraftRow(aircraft_id=aircraft_id, **audit.created(actor))
            )


def _check_program_name(session: Session, name: str) -> None:
    if session.scalar(select(ProgramRow.id).where(ProgramRow.name == name)) is not None:
        raise ValidationError(f"A program named {name} already exists.")


def _check_configuration_name(session: Session, program_id: int, name: str) -> None:
    found = session.scalar(
        select(ConfigurationRow.id).where(
            ConfigurationRow.program_id == program_id, ConfigurationRow.name == name
        )
    )
    if found is not None:
        raise ValidationError(f"A configuration named {name} already exists.")
