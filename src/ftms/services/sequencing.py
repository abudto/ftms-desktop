"""Planned flights and their test sequences, with the safety gate (SRS section 3.7)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import (
    CardRow,
    FlightCardRow,
    FlightRow,
    PointRow,
    PrerequisiteRow,
    ProgramAircraftRow,
)
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.risk import RiskLevel
from ftms.domain.statuses import FlightStatus, PointResult, TestPointStatus
from ftms.services import audit, coverage
from ftms.services.aircraft import Aircraft, aircraft_from_row
from ftms.services.inputs import FlightInput
from ftms.services.programs import writable_program
from ftms.services.requirements import check_configuration
from ftms.services.test_cards import Card, card_from_row, card_number
from ftms.services.test_points import Point, change_point_status, point_from_row

_TABLE = FlightRow.__tablename__


@dataclass(frozen=True)
class SequenceItem:
    card: Card
    blocked: str | None  # why the card may not be flown now
    result: PointResult | None


@dataclass(frozen=True)
class Flight:
    id: int
    number: str
    planned_date: date
    aircraft: Aircraft
    configuration_id: int | None
    configuration_name: str | None
    pilot: str
    copilot: str
    fte: str
    status: FlightStatus
    items: tuple[SequenceItem, ...]
    warnings: tuple[str, ...]  # prerequisites and high risk
    buildup_warnings: tuple[str, ...]
    buildup_acknowledged_by: str | None  # for the sequence as it is now

    @property
    def closed(self) -> bool:
        return self.status is FlightStatus.CLOSED

    @property
    def needs_acknowledgement(self) -> bool:
        return bool(self.buildup_warnings) and self.buildup_acknowledged_by is None


class SequenceService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def find(self, program_id: int) -> list[Flight]:
        with self._sessions() as session:
            rows = session.scalars(
                select(FlightRow)
                .where(FlightRow.program_id == program_id)
                .order_by(FlightRow.planned_date, FlightRow.id)
            )
            return [flight_from_row(session, row) for row in rows]

    def get(self, flight_id: int) -> Flight:
        with self._sessions() as session:
            return flight_from_row(session, flight_row(session, flight_id))

    def create(self, program_id: int, content: FlightInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            _check_number(session, program_id, content.flight_number)
            _check_aircraft(session, program_id, content.aircraft_id)
            check_configuration(session, program_id, content.configuration_id)
            row = FlightRow(
                program_id=program_id,
                **content.model_dump(),
                status=FlightStatus.PLANNED,
                debrief_summary="",
                **audit.created(actor),
            )
            session.add(row)
            session.flush()
            audit.record_status(session, _TABLE, row.id, None, row.status, actor)
            return row.id

    def update(self, flight_id: int, content: FlightInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            if content.flight_number != row.flight_number:
                _check_number(session, row.program_id, content.flight_number)
            _check_aircraft(session, row.program_id, content.aircraft_id)
            check_configuration(session, row.program_id, content.configuration_id)
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def add_card(self, flight_id: int, card_id: int, actor: Actor) -> None:
        """Put a card at the end of the sequence. This is where the safety gate stands."""
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            card = session.get(CardRow, card_id)
            if card is None or card.program_id != row.program_id:
                raise ValidationError("Choose a test card of this program.")
            if any(item.test_card_id == card_id for item in row.cards):
                raise ValidationError(f"{card_number(card)} is already in this sequence.")
            coverage.assert_cleared_for_flight(session, card.test_point_id)
            point = card.point
            if point.status != TestPointStatus.READY:
                other = coverage.open_flight(session, point.id)
                where = f" on flight {other.flight_number}" if other else ""
                raise ValidationError(
                    f"{point_from_row(point).number} is {point.status}{where}, "
                    "so its card cannot be added."
                )
            last = max((item.sequence_order for item in row.cards), default=0)
            row.cards.append(
                FlightCardRow(test_card_id=card_id, sequence_order=last + 1, **audit.created(actor))
            )
            comment = f"{card_number(card)} added to flight {row.flight_number}"
            change_point_status(session, point, TestPointStatus.SCHEDULED, actor, comment)
            audit.mark_updated(row, actor)

    def remove_card(self, flight_id: int, card_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            item = _item(row, card_id)
            if item.log is not None:
                raise ValidationError(
                    f"{card_number(item.card)} has a logged result, so it cannot be removed."
                )
            row.cards.remove(item)
            if item.card.point.status == TestPointStatus.SCHEDULED:
                comment = f"{card_number(item.card)} removed from flight {row.flight_number}"
                change_point_status(session, item.card.point, TestPointStatus.READY, actor, comment)
            audit.mark_updated(row, actor)

    def reorder(self, flight_id: int, card_ids: Sequence[int], actor: Actor) -> None:
        """Set the order of the sequence. The same cards must be in it."""
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            if sorted(card_ids) != sorted(item.test_card_id for item in row.cards):
                raise ValidationError("The sequence has changed. Try again.")
            for position, card_id in enumerate(card_ids, start=1):
                _item(row, card_id).sequence_order = position
            audit.mark_updated(row, actor)

    def acknowledge_buildup(self, flight_id: int, actor: Actor) -> None:
        """Accept the build-up warnings of the sequence as it is now (SRS-SEQ-006)."""
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            flight = flight_from_row(session, row)
            if not flight.buildup_warnings:
                raise ValidationError("There is no build-up warning to acknowledge.")
            row.buildup_ack, row.buildup_ack_by = _signature(flight.items), actor.name
            audit.mark_updated(row, actor)
            comment = "Build-up warning acknowledged: " + " ".join(flight.buildup_warnings)
            audit.record_status(session, _TABLE, row.id, row.status, row.status, actor, comment)

    def for_document(self, flight_id: int) -> Flight:
        """The sequence for its PDF, checked again against the safety gate (SRS-SEQ-009)."""
        with self._sessions() as session:
            row = flight_row(session, flight_id)
            if not row.cards:
                raise ValidationError("The sequence is empty, so there is nothing to print.")
            for item in row.cards:
                coverage.assert_cleared_for_flight(session, item.card.test_point_id)
            flight = flight_from_row(session, row)
        if flight.needs_acknowledgement:
            raise ValidationError(
                "Acknowledge the build-up warning first, or change the order of the cards."
            )
        return flight

    def prerequisites(self, point_id: int) -> list[Point]:
        with self._sessions() as session:
            return [point_from_row(row) for row in _prerequisites(session, point_id)]

    def set_prerequisites(self, point_id: int, required_ids: Sequence[int], actor: Actor) -> None:
        """Set the points that must be Cleared before this one (SRS-SEQ-004)."""
        with self._sessions.begin() as session:
            point = session.get(PointRow, point_id)
            if point is None:
                raise NotFoundError("This test point does not exist.")
            writable_program(session, point.program_id)
            old = {row.requires_test_point_id: row for row in _links(session, point_id)}
            for required_id in dict.fromkeys(required_ids):
                required = session.get(PointRow, required_id)
                if required is None or required.program_id != point.program_id:
                    raise ValidationError("Choose test points of this program.")
                if required_id == point_id or _depends_on(session, required_id, point_id):
                    raise ValidationError(
                        f"{point_from_row(required).number} already depends on "
                        f"{point_from_row(point).number}, so neither could be flown first."
                    )
                if required_id not in old:
                    session.add(
                        PrerequisiteRow(
                            test_point_id=point_id,
                            requires_test_point_id=required_id,
                            **audit.created(actor),
                        )
                    )
            for required_id, link in old.items():
                if required_id not in required_ids:
                    session.delete(link)


def flight_row(session: Session, flight_id: int) -> FlightRow:
    row = session.get(FlightRow, flight_id)
    if row is None:
        raise NotFoundError("This flight does not exist.")
    return row


def open_flight_row(session: Session, flight_id: int) -> FlightRow:
    row = flight_row(session, flight_id)
    writable_program(session, row.program_id)
    if row.status == FlightStatus.CLOSED:
        raise ValidationError(f"Flight {row.flight_number} is closed, so it can only be read.")
    return row


def flight_from_row(session: Session, row: FlightRow) -> Flight:
    closed = row.status == FlightStatus.CLOSED
    items = tuple(
        SequenceItem(
            card=card_from_row(session, item.card),
            blocked=None
            if closed or item.log
            else coverage.why_not_approved(session, item.card.test_point_id),
            result=PointResult(item.log.result) if item.log else None,
        )
        for item in sorted(row.cards, key=lambda item: item.sequence_order)
    )
    acknowledged = row.buildup_ack is not None and row.buildup_ack == _signature(items)
    warnings = () if closed else (*_order_warnings(session, items), *_risk_warnings(items))
    return Flight(
        id=row.id,
        number=row.flight_number,
        planned_date=row.planned_date,
        aircraft=aircraft_from_row(row.aircraft),
        configuration_id=row.configuration_id,
        configuration_name=row.configuration.name if row.configuration else None,
        pilot=row.pilot,
        copilot=row.copilot,
        fte=row.fte,
        status=FlightStatus(row.status),
        items=items,
        warnings=warnings,
        buildup_warnings=() if closed else _buildup_warnings(items),
        buildup_acknowledged_by=row.buildup_ack_by if acknowledged else None,
    )


def _check_number(session: Session, program_id: int, number: str) -> None:
    found = session.scalar(
        select(FlightRow.id).where(
            FlightRow.program_id == program_id, FlightRow.flight_number == number
        )
    )
    if found is not None:
        raise ValidationError(f"Flight {number} already exists.")


def _check_aircraft(session: Session, program_id: int, aircraft_id: int) -> None:
    if session.get(ProgramAircraftRow, (program_id, aircraft_id)) is None:
        raise ValidationError("Choose an aircraft of this program.")


def _item(row: FlightRow, card_id: int) -> FlightCardRow:
    for item in row.cards:
        if item.test_card_id == card_id:
            return item
    raise NotFoundError("This card is not in the sequence.")


def _signature(items: Sequence[SequenceItem]) -> str:
    """Order and risks. An acknowledgement counts only while this stays the same."""
    return " ".join(f"{item.card.id}:{int(item.card.risk or 0)}" for item in items)


def _buildup_warnings(items: Sequence[SequenceItem]) -> tuple[str, ...]:
    """Cards that come after a card with a higher risk (SRS-SEQ-006)."""
    warnings = []
    highest: Card | None = None
    for item in items:
        card = item.card
        if card.risk is None:
            continue
        if highest is not None and highest.risk is not None and card.risk < highest.risk:
            warnings.append(
                f"{card.number} (risk {_name(card.risk)}) comes after {highest.number} "
                f"(risk {_name(highest.risk)})."
            )
        elif highest is None or highest.risk is None or card.risk > highest.risk:
            highest = card
    return tuple(warnings)


def _risk_warnings(items: Sequence[SequenceItem]) -> list[str]:
    return [
        f"{item.card.number} is High risk ({item.card.ftha_label})."
        for item in items
        if item.card.risk is RiskLevel.HIGH
    ]


def _order_warnings(session: Session, items: Sequence[SequenceItem]) -> list[str]:
    """Prerequisites that are neither Cleared nor earlier in the sequence (SRS-SEQ-005)."""
    warnings = []
    earlier: set[int] = set()
    for item in items:
        for required in _prerequisites(session, item.card.point.id):
            if required.status != TestPointStatus.CLEARED and required.id not in earlier:
                warnings.append(
                    f"{item.card.number}: {item.card.point.number} needs "
                    f"{point_from_row(required).number} first, which is {required.status} and "
                    "not earlier in this sequence."
                )
        earlier.add(item.card.point.id)
    return warnings


def _links(session: Session, point_id: int) -> list[PrerequisiteRow]:
    query = select(PrerequisiteRow).where(PrerequisiteRow.test_point_id == point_id)
    return [*session.scalars(query)]


def _prerequisites(session: Session, point_id: int) -> list[PointRow]:
    rows = [
        session.get_one(PointRow, row.requires_test_point_id) for row in _links(session, point_id)
    ]
    return sorted(rows, key=lambda row: (row.number_prefix, row.tp_number))


def _depends_on(session: Session, point_id: int, other_id: int) -> bool:
    """Does this point need the other one, directly or through more points?"""
    seen: set[int] = set()
    waiting = [point_id]
    while waiting:
        current = waiting.pop()
        if current == other_id:
            return True
        if current not in seen:
            seen.add(current)
            waiting += [row.requires_test_point_id for row in _links(session, current)]
    return False


def _name(risk: RiskLevel) -> str:
    return risk.name.capitalize()
