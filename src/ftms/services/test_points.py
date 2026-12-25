"""Test points: create from requirements, change, delete and check (SRS section 3.3)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import product

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from ftms.data.program_models import (
    CardRow,
    CounterRow,
    FthaPointRow,
    FthaRow,
    PointRequirementRow,
    PointRow,
    ProgramRow,
    RequirementRow,
)
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.statuses import (
    TEST_POINT_FLOW,
    FthaStatus,
    RequirementStatus,
    TestPointStatus,
    check_transition,
)
from ftms.domain.units import UnitSystem
from ftms.services import audit, coverage
from ftms.services.audit import AuditEntry
from ftms.services.inputs import PointContent, PointInput, RequirementInput, build
from ftms.services.library import LibraryService, Technique, add_used, find_technique
from ftms.services.limits import Conditions, limit_warnings, read_limits
from ftms.services.numbers import point_number, requirement_number
from ftms.services.programs import writable_program
from ftms.services.requirements import (
    PLANNABLE,
    change_requirement_status,
    check_configuration,
)

MAX_GRID = 100
_TABLE = PointRow.__tablename__


@dataclass(frozen=True)
class Point:
    id: int
    number: str
    content: PointInput
    requirement_numbers: tuple[str, ...]
    configuration_name: str | None
    status: TestPointStatus

    @property
    def locked(self) -> bool:
        """After Planned, only the notes can change (SRS-TP-010)."""
        return self.status is not TestPointStatus.PLANNED


def prefill(requirement: RequirementInput) -> dict[str, object]:
    """Values a new point takes from its requirement; a range is left open (SRS-TP-001)."""

    def single(low: float | None, high: float | None) -> float | None:
        return low if low == high else None

    return {
        "title": requirement.title,
        "alt_m": single(requirement.alt_min_m, requirement.alt_max_m),
        "speed": single(requirement.speed_min, requirement.speed_max),
        "speed_type": requirement.speed_type,
        "weight_kg": requirement.weight_kg,
        "cg_pct_mac": requirement.cg_pct_mac,
        "configuration_id": requirement.configuration_id,
        "data_requirements": requirement.parameters,
    }


def grid(
    content: PointInput, altitudes_m: Sequence[float], speeds: Sequence[float]
) -> list[PointInput]:
    """One point for every combination of altitude and speed (SRS-TP-009)."""
    if not altitudes_m or not speeds:
        raise ValidationError("Give at least one altitude and one speed.")
    if len(set(altitudes_m)) < len(altitudes_m) or len(set(speeds)) < len(speeds):
        raise ValidationError("An altitude or speed is listed twice.")
    if len(altitudes_m) * len(speeds) > MAX_GRID:
        raise ValidationError(f"A grid can have up to {MAX_GRID} points.")
    return [
        build(PointInput, **{**content.model_dump(), "alt_m": altitude, "speed": speed})
        for altitude, speed in product(altitudes_m, speeds)
    ]


class PointService:
    def __init__(self, sessions: sessionmaker[Session], library: LibraryService) -> None:
        self._sessions = sessions
        self._library = library

    def find(self, program_id: int, status: TestPointStatus | None = None) -> list[Point]:
        query = (
            select(PointRow)
            .where(PointRow.program_id == program_id)
            .options(selectinload(PointRow.requirements), selectinload(PointRow.configuration))
            .order_by(PointRow.number_prefix, PointRow.tp_number)
        )
        if status is not None:
            query = query.where(PointRow.status == status)
        with self._sessions() as session:
            return [point_from_row(row) for row in session.scalars(query)]

    def get(self, point_id: int) -> Point:
        with self._sessions() as session:
            return point_from_row(_row(session, point_id))

    def history(self, point_id: int) -> list[AuditEntry]:
        with self._sessions() as session:
            return audit.history(session, _TABLE, point_id)

    def create(self, program_id: int, contents: Sequence[PointInput], actor: Actor) -> list[int]:
        """Store new points, all or none, and return their IDs."""
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            return self.add(session, program_id, contents, actor)

    def add(
        self, session: Session, program_id: int, contents: Sequence[PointInput], actor: Actor
    ) -> list[int]:
        """Add new points in the transaction of the caller."""
        known = self._techniques(session)
        ids = []
        for content in contents:
            check_configuration(session, program_id, content.configuration_id)
            technique = find_technique(content.technique_code, known)
            known = add_used(known, [technique])
            first = _plannable_row(session, program_id, content.requirement_ids[0])
            prefix = requirement_number(first)
            row = PointRow(
                program_id=program_id,
                number_prefix=prefix,
                tp_number=_next_number(session, program_id, prefix, actor),
                **content.model_dump(exclude={"requirement_ids", "technique_code"}),
                technique_code=technique,
                status=TestPointStatus.PLANNED,
                **audit.created(actor),
            )
            session.add(row)
            session.flush()
            audit.record_status(session, _TABLE, row.id, None, row.status, actor)
            _link(session, row, content.requirement_ids, actor)
            ids.append(row.id)
        return ids

    def techniques(self) -> list[Technique]:
        """The techniques to offer: those of the library, and those used before (SRS-TP-004)."""
        with self._sessions() as session:
            return self._techniques(session)

    def _techniques(self, session: Session) -> list[Technique]:
        used = session.scalars(select(PointRow.technique_code).distinct())
        return add_used(self._library.techniques(), used)

    def update(self, point_id: int, content: PointInput, actor: Actor) -> None:
        """Change a point. After Planned, only its notes can change (SRS-TP-010)."""
        with self._sessions.begin() as session:
            row = _row(session, point_id)
            writable_program(session, row.program_id)
            old = point_from_row(row).content
            technique = find_technique(content.technique_code, self._techniques(session))
            content = content.model_copy(update={"technique_code": technique})
            if row.status != TestPointStatus.PLANNED:
                if content != old.model_copy(update={"notes": content.notes}):
                    raise ValidationError(
                        f"{point_number(row)} is {row.status}. Only its notes can change now, "
                        "because its hazard analysis was approved for these conditions."
                    )
                row.notes = content.notes
            else:
                _check_not_under_review(session, row, content, old)
                check_configuration(session, row.program_id, content.configuration_id)
                values = content.model_dump(exclude={"requirement_ids"})
                for name, value in values.items():
                    setattr(row, name, value)
                removed = set(old.requirement_ids) - set(content.requirement_ids)
                for link in list(row.links):
                    if link.requirement_id in removed:
                        session.delete(link)
                added = [i for i in content.requirement_ids if i not in old.requirement_ids]
                _link(session, row, added, actor)
            audit.mark_updated(row, actor)

    def delete(self, point_id: int, actor: Actor) -> None:
        """Delete a point that is still Planned (SRS-TP-011). Its audit records stay."""
        with self._sessions.begin() as session:
            row = _row(session, point_id)
            writable_program(session, row.program_id)
            if row.status != TestPointStatus.PLANNED:
                raise ValidationError(
                    f"{point_number(row)} is {row.status}, so it cannot be deleted."
                )
            card = session.scalar(select(CardRow).where(CardRow.test_point_id == row.id))
            if card is not None:
                raise ValidationError(
                    f"{point_number(row)} has test card TC-{card.card_number:03d}, so it cannot be "
                    "deleted."
                )
            covered = session.scalar(
                select(FthaPointRow.ftha_id).where(FthaPointRow.test_point_id == row.id).limit(1)
            )
            if covered is not None:
                ftha = session.get_one(FthaRow, covered)
                raise ValidationError(
                    f"{point_number(row)} is part of {coverage.tha_number(ftha)}, so it cannot be "
                    "deleted."
                )
            comment = f"{point_number(row)}: {row.title}"
            audit.record_status(session, _TABLE, row.id, row.status, "Deleted", actor, comment)
            session.delete(row)

    def limit_warnings(self, program_id: int, contents: Iterable[PointContent]) -> list[list[str]]:
        """For each point, its conditions outside the program limits (SRS-TP-008)."""
        with self._sessions() as session:
            units = UnitSystem(session.get_one(ProgramRow, program_id).unit_system)
            limits = read_limits(session, program_id)
        return [
            limit_warnings(
                Conditions(
                    item.alt_m, item.speed, item.speed_type, item.weight_kg, item.cg_pct_mac
                ),
                limits,
                units,
                one_point=True,
            )
            for item in contents
        ]


def _row(session: Session, point_id: int) -> PointRow:
    row = session.get(PointRow, point_id)
    if row is None:
        raise NotFoundError("This test point does not exist.")
    return row


def change_point_status(
    session: Session,
    row: PointRow,
    new: TestPointStatus,
    actor: Actor,
    comment: str | None = None,
) -> None:
    old = TestPointStatus(row.status)
    check_transition(TEST_POINT_FLOW, old, new)
    row.status = new
    audit.mark_updated(row, actor)
    audit.record_status(session, _TABLE, row.id, old, new, actor, comment)


def _check_not_under_review(
    session: Session, row: PointRow, new: PointInput, old: PointInput
) -> None:
    """The approver must see the conditions that will be flown (SRS-TP-010)."""
    ftha = coverage.current_ftha(session, row.id)
    if ftha is None or ftha.status != FthaStatus.SUBMITTED:
        return
    if new != old.model_copy(update={"notes": new.notes}):
        raise ValidationError(
            f"{point_number(row)} is in {coverage.tha_number(ftha)}, which waits for approval. "
            "Only its notes can change now."
        )


def _next_number(session: Session, program_id: int, prefix: str, actor: Actor) -> int:
    """Count up, also past deleted points, so a number is never reused."""
    counter = session.get(CounterRow, (program_id, prefix))
    if counter is None:
        counter = CounterRow(
            program_id=program_id,
            number_prefix=prefix,
            last_number=0,
            **audit.created(actor),
        )
        session.add(counter)
    counter.last_number += 1
    audit.mark_updated(counter, actor)
    return counter.last_number


def _plannable_row(session: Session, program_id: int, requirement_id: int) -> RequirementRow:
    """A requirement that can have test points (SRS-FTR-007)."""
    row = session.get(RequirementRow, requirement_id)
    if row is None or row.program_id != program_id:
        raise ValidationError("Choose requirements of this program.")
    if row.status not in PLANNABLE:
        raise ValidationError(
            f"{requirement_number(row)} is {row.status}. "
            "Only an accepted requirement can have test points."
        )
    return row


def _link(session: Session, row: PointRow, requirement_ids: Iterable[int], actor: Actor) -> None:
    """Link requirements to a point. The first point makes a requirement Planned."""
    for requirement_id in requirement_ids:
        requirement = _plannable_row(session, row.program_id, requirement_id)
        if requirement.status == RequirementStatus.ACCEPTED:
            change_requirement_status(session, requirement, RequirementStatus.PLANNED, actor)
        session.add(
            PointRequirementRow(
                test_point_id=row.id, requirement_id=requirement_id, **audit.created(actor)
            )
        )


def point_from_row(row: PointRow) -> Point:
    requirements = sorted(row.requirements, key=lambda item: item.ftr_number)
    values = {name: getattr(row, name) for name in PointInput.model_fields if hasattr(row, name)}
    values["requirement_ids"] = tuple(item.id for item in requirements)
    return Point(
        id=row.id,
        number=point_number(row),
        content=PointInput.model_validate(values),
        requirement_numbers=tuple(requirement_number(item) for item in requirements),
        configuration_name=row.configuration.name if row.configuration else None,
        status=TestPointStatus(row.status),
    )
