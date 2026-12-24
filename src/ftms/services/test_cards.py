"""Test cards, written from test points (SRS section 3.6)."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import CardRow, FlightCardRow, PointRow, ProgramRow
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.risk import RiskLevel
from ftms.domain.statuses import FthaStatus, TestPointStatus
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services import audit, coverage
from ftms.services.hazards import ftha_from_row
from ftms.services.inputs import CardInput, LimitsInput
from ftms.services.limits import read_limits
from ftms.services.programs import writable_program
from ftms.services.test_points import Point, point_from_row


@dataclass(frozen=True)
class Card:
    id: int
    number: str
    point: Point
    content: CardInput
    ftha_label: str | None
    risk: RiskLevel | None
    approved: bool  # the FTHA that covers the point is approved

    @property
    def ftha_text(self) -> str:
        """What a card shows about its hazard analysis (SRS-CARD-002, SRS-CARD-005)."""
        if self.ftha_label is None:
            return "FTHA not approved (none covers this point)"
        if not self.approved:
            return f"FTHA not approved ({self.ftha_label})"
        risk = self.risk.name.capitalize() if self.risk else "Not rated"
        return f"{self.ftha_label}, risk {risk}"


class CardService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def find(self, program_id: int) -> list[Card]:
        with self._sessions() as session:
            rows = session.scalars(
                select(CardRow)
                .where(CardRow.program_id == program_id)
                .order_by(CardRow.card_number)
            )
            return [card_from_row(session, row) for row in rows]

    def get(self, card_id: int) -> Card:
        with self._sessions() as session:
            return card_from_row(session, _row(session, card_id))

    def points_without_card(self, program_id: int) -> list[Point]:
        with self._sessions() as session:
            rows = session.scalars(
                select(PointRow)
                .where(
                    PointRow.program_id == program_id,
                    PointRow.id.not_in(select(CardRow.test_point_id)),
                )
                .order_by(PointRow.number_prefix, PointRow.tp_number)
            )
            return [point_from_row(row) for row in rows]

    def prefill(self, point_id: int) -> dict[str, str]:
        """Text a new card takes from its point and the program limits (SRS-CARD-001)."""
        with self._sessions() as session:
            point = session.get_one(PointRow, point_id)
            units = UnitSystem(session.get_one(ProgramRow, point.program_id).unit_system)
            limits = read_limits(session, point.program_id)
            procedures = (item.procedure for item in point.requirements)
            procedure = next(filter(None, procedures), "")
            return {
                "procedure_steps": procedure,
                "data_to_record": point.data_requirements,
                "limits": _limits_text(limits, units),
            }

    def create(self, point_id: int, content: CardInput, actor: Actor) -> int:
        with self._sessions.begin() as session:
            point = session.get(PointRow, point_id)
            if point is None:
                raise NotFoundError("This test point does not exist.")
            writable_program(session, point.program_id)
            if session.scalar(select(CardRow.id).where(CardRow.test_point_id == point_id)):
                raise ValidationError(f"{point_from_row(point).number} already has a test card.")
            last = session.scalar(
                select(func.max(CardRow.card_number)).where(CardRow.program_id == point.program_id)
            )
            row = CardRow(
                program_id=point.program_id,
                card_number=(last or 0) + 1,
                test_point_id=point_id,
                **content.model_dump(),
                **audit.created(actor),
            )
            session.add(row)
            session.flush()
            return row.id

    def update(self, card_id: int, content: CardInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _row(session, card_id)
            writable_program(session, row.program_id)
            if row.point.status in (TestPointStatus.FLOWN, TestPointStatus.CLEARED):
                raise ValidationError(
                    f"{card_number(row)} has been flown, so it cannot change any more."
                )
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            audit.mark_updated(row, actor)

    def delete(self, card_id: int, actor: Actor) -> None:
        """Delete a card that was never put into a sequence (SRS-DATA-005)."""
        with self._sessions.begin() as session:
            row = _row(session, card_id)
            writable_program(session, row.program_id)
            used = select(FlightCardRow.flight_id).where(FlightCardRow.test_card_id == card_id)
            if session.scalar(used.limit(1)) is not None:
                raise ValidationError(
                    f"{card_number(row)} is in a test sequence, so it cannot be deleted."
                )
            session.delete(row)


def card_number(row: CardRow) -> str:
    return f"TC-{row.card_number:03d}"


def card_from_row(session: Session, row: CardRow) -> Card:
    ftha = coverage.current_ftha(session, row.test_point_id)
    found = ftha_from_row(ftha) if ftha is not None else None
    return Card(
        id=row.id,
        number=card_number(row),
        point=point_from_row(row.point),
        content=CardInput.model_validate(row),
        ftha_label=found.label if found else None,
        risk=found.overall_risk if found else None,
        approved=found is not None and found.status is FthaStatus.APPROVED,
    )


def _row(session: Session, card_id: int) -> CardRow:
    row = session.get(CardRow, card_id)
    if row is None:
        raise NotFoundError("This test card does not exist.")
    return row


def _limits_text(limits: LimitsInput, units: UnitSystem) -> str:
    lines = []
    if limits.vmo_kcas is not None:
        lines.append(f"Vmo {limits.vmo_kcas:g} KCAS")
    if limits.mmo is not None:
        lines.append(f"Mmo Mach {limits.mmo:g}")
    if limits.max_alt_m is not None:
        top = format_quantity(limits.max_alt_m, Quantity.ALTITUDE, units)
        lines.append(f"Maximum altitude {top}")
    if limits.nz_min is not None:
        lines.append(f"Minimum load factor {limits.nz_min:g} g")
    if limits.nz_max is not None:
        lines.append(f"Maximum load factor {limits.nz_max:g} g")
    return "\n".join(lines)
