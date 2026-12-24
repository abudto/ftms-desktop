"""Which hazard analysis covers a test point, and is it approved? (SRS-HA-001, SRS-SEQ-003)"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ftms.data.program_models import (
    CardRow,
    FlightCardRow,
    FlightRow,
    FthaPointRow,
    FthaRow,
    PointLogRow,
    PointRow,
)
from ftms.domain.errors import SafetyGateError
from ftms.domain.statuses import FlightStatus, FthaStatus
from ftms.services.numbers import point_number


def tha_number(row: FthaRow) -> str:
    return f"THA-{row.tha_number:03d}"


def current_ftha(session: Session, point_id: int) -> FthaRow | None:
    """The one current revision that covers this point, in any status."""
    return session.scalar(
        select(FthaRow)
        .join(FthaPointRow, FthaPointRow.ftha_id == FthaRow.id)
        .where(FthaPointRow.test_point_id == point_id, FthaRow.is_current)
    )


def approved_ftha(session: Session, point_id: int) -> FthaRow | None:
    row = current_ftha(session, point_id)
    return row if row is not None and row.status == FthaStatus.APPROVED else None


def why_not_approved(session: Session, point_id: int) -> str | None:
    """A readable reason why this point may not be flown yet, or None when it may."""
    row = current_ftha(session, point_id)
    if row is not None and row.status == FthaStatus.APPROVED:
        return None
    point = session.get_one(PointRow, point_id)
    number = point_number(point)
    if row is None:
        return f"{number} is not covered by a hazard analysis."
    return f"{number} is covered by {tha_number(row)} rev {row.revision}, which is {row.status}."


def assert_cleared_for_flight(session: Session, point_id: int) -> None:
    """The safety gate: refuse a point without an approved analysis (SRS-SEQ-003, -009)."""
    reason = why_not_approved(session, point_id)
    if reason is not None:
        raise SafetyGateError(reason)


def open_flight(session: Session, point_id: int) -> FlightRow | None:
    """The flight that is going to fly this point: not closed, and no result logged yet."""
    return session.scalar(
        select(FlightRow)
        .join(FlightCardRow, FlightCardRow.flight_id == FlightRow.id)
        .join(CardRow, CardRow.id == FlightCardRow.test_card_id)
        .outerjoin(
            PointLogRow,
            (PointLogRow.flight_id == FlightRow.id) & (PointLogRow.test_card_id == CardRow.id),
        )
        .where(
            CardRow.test_point_id == point_id,
            FlightRow.status != FlightStatus.CLOSED,
            PointLogRow.id.is_(None),
        )
        .limit(1)
    )


def configuration_lock(session: Session, configuration_id: int) -> FthaRow | None:
    """A submitted or approved analysis that depends on this configuration (SRS-PRG-002)."""
    return session.scalar(
        select(FthaRow)
        .join(FthaPointRow, FthaPointRow.ftha_id == FthaRow.id)
        .join(PointRow, PointRow.id == FthaPointRow.test_point_id)
        .where(
            PointRow.configuration_id == configuration_id,
            FthaRow.is_current,
            FthaRow.status.in_((FthaStatus.SUBMITTED, FthaStatus.APPROVED)),
        )
        .limit(1)
    )
