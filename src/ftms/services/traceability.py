"""From requirement to result: one row per test point (SRS section 3.10)."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import CardRow, FlightCardRow, FlightRow, PointRow
from ftms.domain.risk import RiskLevel
from ftms.domain.statuses import TestPointStatus
from ftms.services import coverage
from ftms.services.hazards import ftha_from_row
from ftms.services.test_cards import card_number
from ftms.services.test_points import point_from_row

COLUMNS = ("Requirements", "Test point", "Title", "FTHA", "Risk", "Card", "Flights", "Status")


@dataclass(frozen=True)
class TraceRow:
    requirements: tuple[str, ...]
    point: str
    title: str
    ftha: str | None  # with its revision and status
    risk: RiskLevel | None
    card: str | None
    flights: tuple[tuple[str, str], ...]  # flight number and result, in flight order
    status: TestPointStatus

    def texts(self) -> tuple[str, ...]:
        """The row in the order of COLUMNS."""
        return (
            ", ".join(self.requirements),
            self.point,
            self.title,
            self.ftha or "None",
            self.risk.name.capitalize() if self.risk else "",
            self.card or "None",
            "; ".join(f"{number}: {result}" for number, result in self.flights),
            self.status,
        )


class TraceabilityService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def rows(
        self,
        program_id: int,
        requirement: str | None = None,
        status: TestPointStatus | None = None,
        flight: str | None = None,
    ) -> list[TraceRow]:
        """The matrix, optionally for one requirement ID, status or flight number."""
        query = (
            select(PointRow)
            .where(PointRow.program_id == program_id)
            .order_by(PointRow.technique_code, PointRow.tp_number)
        )
        with self._sessions() as session:
            rows = [_trace(session, row) for row in session.scalars(query)]
        return [
            row
            for row in rows
            if (requirement is None or requirement in row.requirements)
            and (status is None or row.status == status)
            and (flight is None or flight in {number for number, _ in row.flights})
        ]


def _trace(session: Session, row: PointRow) -> TraceRow:
    point = point_from_row(row)
    ftha = coverage.current_ftha(session, row.id)
    analysis = ftha_from_row(ftha) if ftha else None
    card = session.scalar(select(CardRow).where(CardRow.test_point_id == row.id))
    flights = []
    if card is not None:
        items = session.scalars(
            select(FlightCardRow)
            .join(FlightRow, FlightRow.id == FlightCardRow.flight_id)
            .where(FlightCardRow.test_card_id == card.id)
            .order_by(FlightRow.planned_date, FlightRow.id)
        )
        for item in items:
            number = session.get_one(FlightRow, item.flight_id).flight_number
            flights.append((number, item.log.result if item.log else "Not logged"))
    return TraceRow(
        requirements=point.requirement_numbers,
        point=point.number,
        title=point.content.title,
        ftha=f"{analysis.label} ({analysis.status})" if analysis else None,
        risk=analysis.overall_risk if analysis else None,
        card=card_number(card) if card else None,
        flights=tuple(flights),
        status=point.status,
    )
