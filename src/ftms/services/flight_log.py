"""The log of a flight: times, results per card and free-text entries (SRS section 3.8)."""

from dataclasses import dataclass
from datetime import datetime

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import (
    AuditRow,
    FlightCardRow,
    FlightRow,
    LogEntryRow,
    PointLogRow,
    PointRequirementRow,
    PointRow,
    RequirementRow,
)
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor, Role
from ftms.domain.statuses import FlightStatus, PointResult, RequirementStatus, TestPointStatus
from ftms.services import audit, coverage
from ftms.services.inputs import FlightLogInput, PointLogInput
from ftms.services.numbers import requirement_number
from ftms.services.programs import writable_program
from ftms.services.requirements import (
    change_requirement_status,
    check_configuration,
)
from ftms.services.sequencing import Flight, flight_from_row, flight_row, open_flight_row
from ftms.services.test_cards import Card, card_from_row, card_number
from ftms.services.test_points import change_point_status

_TABLE = FlightRow.__tablename__
_CARD = TypeAdapter(Card)


@dataclass(frozen=True)
class CardLog:
    card: Card  # as it was when the result was logged
    log: PointLogInput | None


@dataclass(frozen=True)
class LogEntry:
    timestamp: datetime
    text: str
    author: str
    after_closing: bool


@dataclass(frozen=True)
class FlightLog:
    flight: Flight
    details: FlightLogInput
    cards: tuple[CardLog, ...]
    entries: tuple[LogEntry, ...]
    debrief_summary: str
    warnings: tuple[str, ...]
    closed_at: datetime | None
    closed_by: str | None
    requirement_changes: tuple[str, ...]


class FlightLogService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, flight_id: int) -> FlightLog:
        with self._sessions() as session:
            return _log(session, flight_row(session, flight_id))

    def save_details(self, flight_id: int, content: FlightLogInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            check_configuration(session, row.program_id, content.configuration_id)
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def record(self, flight_id: int, card_id: int, content: PointLogInput, actor: Actor) -> None:
        """Log or correct the result of a card, and move its point along (SRS-LOG-003)."""
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            item = session.get(FlightCardRow, (flight_id, card_id))
            if item is None:
                raise NotFoundError("This card is not in the sequence.")
            point = item.card.point
            was_good = item.log is not None and item.log.result == PointResult.GOOD
            is_good = content.result is PointResult.GOOD
            comment = f"{content.result} on flight {row.flight_number}"
            if item.log is None:
                if point.status != TestPointStatus.SCHEDULED:
                    coverage.assert_cleared_for_flight(session, point.id)
                    raise ValidationError(f"The test point is {point.status}, not Scheduled.")
            elif is_good and not was_good:
                # A correction to Good: take the point back from where Repeat had put it.
                coverage.assert_cleared_for_flight(session, point.id)
                other = coverage.open_flight(session, point.id)
                if other is not None:
                    raise ValidationError(
                        f"The point is now scheduled on flight {other.flight_number}. "
                        "Remove its card there first."
                    )
                change_point_status(session, point, TestPointStatus.SCHEDULED, actor, comment)
            if is_good and not was_good:
                change_point_status(session, point, TestPointStatus.FLOWN, actor, comment)
            elif not is_good and (item.log is None or was_good):
                _back(session, point, actor, comment)
            if item.log is None:
                card = card_from_row(session, item.card)
                log = PointLogRow(
                    flight_id=flight_id,
                    test_card_id=card_id,
                    snapshot_json=_CARD.dump_json(card).decode(),
                    **audit.created(actor),
                )
                session.add(log)
            else:
                log = item.log
                audit.mark_updated(log, actor)
            for name, value in content.model_dump().items():
                setattr(log, name, value)

    def add_entry(self, flight_id: int, timestamp: datetime, text: str, actor: Actor) -> None:
        """Add a free-text entry. After closing, this is still possible as a note."""
        if not text.strip():
            raise ValidationError("Text is required.")
        with self._sessions.begin() as session:
            row = flight_row(session, flight_id)
            writable_program(session, row.program_id)
            session.add(
                LogEntryRow(
                    flight_id=flight_id,
                    timestamp_utc=timestamp,
                    text=text.strip(),
                    **audit.created(actor),
                )
            )

    def set_debrief(self, flight_id: int, text: str, actor: Actor) -> None:
        """Write the debrief summary for the report, also after closing (SRS-RPT-003)."""
        with self._sessions.begin() as session:
            row = flight_row(session, flight_id)
            writable_program(session, row.program_id)
            row.debrief_summary = text.strip()
            audit.mark_updated(row, actor)

    def close(self, flight_id: int, actor: Actor) -> None:
        """The FTE confirms the log. Good points are cleared when they have enough good runs."""
        with self._sessions.begin() as session:
            row = open_flight_row(session, flight_id)
            if actor.role is not Role.FTE:
                raise ValidationError("Only someone acting as Flight test engineer can do this.")
            if problems := _close_problems(row):
                raise ValidationError(*problems)
            row.status = FlightStatus.CLOSED
            audit.mark_updated(row, actor)
            audit.record_status(
                session, _TABLE, row.id, FlightStatus.PLANNED, FlightStatus.CLOSED, actor
            )
            session.flush()
            comment = _closed_comment(row)
            for item in row.cards:
                point = item.card.point
                if item.log is None or item.log.result != PointResult.GOOD:
                    continue
                if _good_runs(session, item.test_card_id) >= point.runs_required:
                    change_point_status(session, point, TestPointStatus.CLEARED, actor, comment)
                else:
                    _back(session, point, actor, f"{comment}, more good runs are required")
            session.flush()
            _satisfy_requirements(session, row, actor, comment)


def _back(session: Session, point: PointRow, actor: Actor, comment: str) -> None:
    """Return a point to Ready, or to Planned when its analysis is no longer approved."""
    approved = coverage.approved_ftha(session, point.id) is not None
    new = TestPointStatus.READY if approved else TestPointStatus.PLANNED
    change_point_status(session, point, new, actor, comment)


def _close_problems(row: FlightRow) -> list[str]:
    problems = []
    if row.takeoff_utc is None or row.landing_utc is None:
        problems.append("Enter the takeoff and landing times.")
    if not row.cards:
        problems.append("The flight has no test cards.")
    for item in row.cards:
        if item.log is None:
            problems.append(f"{card_number(item.card)}: enter a result (No-test if not flown).")
    return problems


def _good_runs(session: Session, card_id: int) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(PointLogRow)
        .join(FlightRow, FlightRow.id == PointLogRow.flight_id)
        .where(
            PointLogRow.test_card_id == card_id,
            PointLogRow.result == PointResult.GOOD,
            FlightRow.status == FlightStatus.CLOSED,
        )
    )
    return count or 0


def _satisfy_requirements(session: Session, row: FlightRow, actor: Actor, comment: str) -> None:
    """A requirement is satisfied when all its points are Cleared (SRS-FTR-006)."""
    point_ids = [item.card.test_point_id for item in row.cards]
    query = (
        select(RequirementRow)
        .join(PointRequirementRow, PointRequirementRow.requirement_id == RequirementRow.id)
        .where(PointRequirementRow.test_point_id.in_(point_ids))
        .distinct()
    )
    for requirement in session.scalars(query).all():
        open_points = session.scalar(
            select(func.count())
            .select_from(PointRow)
            .join(PointRequirementRow, PointRequirementRow.test_point_id == PointRow.id)
            .where(
                PointRequirementRow.requirement_id == requirement.id,
                PointRow.status != TestPointStatus.CLEARED,
            )
        )
        if requirement.status == RequirementStatus.PLANNED and not open_points:
            satisfied = RequirementStatus.SATISFIED
            change_requirement_status(session, requirement, satisfied, actor, comment)


def _closed_comment(row: FlightRow) -> str:
    return f"Flight {row.flight_number} closed"


def _log(session: Session, row: FlightRow) -> FlightLog:
    closing = session.scalar(
        select(AuditRow).where(
            AuditRow.table_name == _TABLE,
            AuditRow.record_id == row.id,
            AuditRow.new_value == FlightStatus.CLOSED,
        )
    )
    closed_at = closing.timestamp_utc if closing else None
    cards = []
    for item in sorted(row.cards, key=lambda item: item.sequence_order):
        if item.log is None:
            cards.append(CardLog(card_from_row(session, item.card), None))
        else:
            card = _CARD.validate_json(item.log.snapshot_json)
            cards.append(CardLog(card, PointLogInput.model_validate(item.log)))
    entries = [
        LogEntry(
            entry.timestamp_utc,
            entry.text,
            entry.created_by,
            closed_at is not None and entry.created_at > closed_at,
        )
        for entry in sorted(row.entries, key=lambda entry: (entry.timestamp_utc, entry.id))
    ]
    details = FlightLogInput.model_validate(row)
    return FlightLog(
        flight=flight_from_row(session, row),
        details=details,
        cards=tuple(cards),
        entries=tuple(entries),
        debrief_summary=row.debrief_summary,
        warnings=tuple(_time_warnings(details, cards)),
        closed_at=closed_at,
        closed_by=closing.user_name if closing else None,
        requirement_changes=tuple(_requirement_changes(session, row)),
    )


def _time_warnings(details: FlightLogInput, cards: list[CardLog]) -> list[str]:
    """Time on condition outside the flight (SRS-LOG-006)."""
    warnings = []
    for item in cards:
        if item.log is None:
            continue
        times = [item.log.on_condition_start_utc, item.log.on_condition_end_utc]
        given = [time for time in times if time is not None]
        before = details.takeoff_utc is not None and any(t < details.takeoff_utc for t in given)
        after = details.landing_utc is not None and any(t > details.landing_utc for t in given)
        if before or after:
            warnings.append(
                f"{item.card.number}: the time on condition is not between takeoff and landing."
            )
    return warnings


def _requirement_changes(session: Session, row: FlightRow) -> list[str]:
    query = (
        select(AuditRow, RequirementRow)
        .join(RequirementRow, RequirementRow.id == AuditRow.record_id)
        .where(
            AuditRow.table_name == RequirementRow.__tablename__,
            AuditRow.comment == _closed_comment(row),
            RequirementRow.program_id == row.program_id,
        )
        .order_by(RequirementRow.ftr_number)
    )
    return [
        f"{requirement_number(requirement)}: {requirement.title}, "
        f"{entry.old_value} → {entry.new_value}"
        for entry, requirement in session.execute(query)
    ]
