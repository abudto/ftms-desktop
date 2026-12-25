"""Flight test hazard analyses: write, submit, approve and revise (SRS section 3.4)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import (
    FthaContributorRow,
    FthaHazardRow,
    FthaPointRow,
    FthaRow,
    PointRow,
)
from ftms.domain.envelope import regions
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor, Role
from ftms.domain.risk import RiskLevel, overall_risk
from ftms.domain.statuses import (
    FTHA_FLOW,
    FthaStatus,
    TestPointStatus,
    check_transition,
)
from ftms.services import audit, coverage
from ftms.services.audit import AuditEntry
from ftms.services.inputs import FthaInput, HazardInput
from ftms.services.library import LibraryService, Suggestion, suggest
from ftms.services.limits import read_limits
from ftms.services.programs import writable_program
from ftms.services.risk import rate, read_risk_matrix, recalculate_open
from ftms.services.test_points import Point, change_point_status, point_from_row

MIN_REASON_LENGTH = 10  # SRS-HA-009
DISCLAIMER = (
    "Suggested hazards are a starting point. The flight test engineer and the approver are "
    "responsible for a complete hazard analysis."
)
_TABLE = FthaRow.__tablename__
_HAZARD_FIELDS = tuple(HazardInput.model_fields)
_POINT = TypeAdapter(Point)


@dataclass(frozen=True)
class Hazard:
    id: int
    content: HazardInput
    risk_before: RiskLevel | None
    risk_after: RiskLevel | None
    library_hazard_id: int | None
    library_version: int | None


@dataclass(frozen=True)
class Ftha:
    id: int
    number: str
    revision: int
    is_current: bool
    title: str
    points: tuple[Point, ...]  # as submitted, once it is submitted
    hazards: tuple[Hazard, ...]
    raised_risk: RiskLevel | None
    overall_risk: RiskLevel | None
    status: FthaStatus
    author: str
    approver: str | None
    approved_at: datetime | None
    rejection_reason: str | None

    @property
    def label(self) -> str:
        return f"{self.number} rev {self.revision}"

    @property
    def techniques(self) -> tuple[str, ...]:
        """The techniques of its points. A point can have none."""
        return tuple(sorted({point.content.technique_code for point in self.points} - {""}))


class HazardService:
    def __init__(self, sessions: sessionmaker[Session], library: LibraryService) -> None:
        self._sessions = sessions
        self._library = library

    def find(self, program_id: int, include_old: bool = False) -> list[Ftha]:
        query = select(FthaRow).where(FthaRow.program_id == program_id)
        if not include_old:
            query = query.where(FthaRow.is_current)
        with self._sessions() as session:
            rows = session.scalars(query.order_by(FthaRow.tha_number, FthaRow.revision.desc()))
            return [ftha_from_row(row) for row in rows]

    def get(self, ftha_id: int) -> Ftha:
        with self._sessions() as session:
            return ftha_from_row(_row(session, ftha_id))

    def history(self, ftha_id: int) -> list[AuditEntry]:
        with self._sessions() as session:
            return audit.history(session, _TABLE, ftha_id)

    def available_points(self, program_id: int, ftha_id: int | None = None) -> list[Point]:
        """Points this analysis can cover: its own, and planned ones that have no analysis."""
        with self._sessions() as session:
            own = {link.test_point_id for link in _row(session, ftha_id).links} if ftha_id else {0}
            taken = (
                select(FthaPointRow.test_point_id)
                .join(FthaRow, FthaRow.id == FthaPointRow.ftha_id)
                .where(FthaRow.is_current)
            )
            free = (PointRow.status == TestPointStatus.PLANNED) & PointRow.id.not_in(taken)
            rows = session.scalars(
                select(PointRow)
                .where(PointRow.program_id == program_id, free | PointRow.id.in_(own))
                .order_by(PointRow.number_prefix, PointRow.tp_number)
            )
            return [point_from_row(row) for row in rows]

    def create(self, program_id: int, content: FthaInput, actor: Actor) -> int:
        """Start an analysis in Draft, and return its ID."""
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            if not content.point_ids:
                raise ValidationError("Choose at least one test point.")
            last = session.scalar(
                select(func.max(FthaRow.tha_number)).where(FthaRow.program_id == program_id)
            )
            row = FthaRow(
                program_id=program_id,
                tha_number=(last or 0) + 1,
                revision=0,
                is_current=True,
                title=content.title,
                raised_risk=content.raised_risk,
                status=FthaStatus.DRAFT,
                author=actor.name,
                **audit.created(actor),
            )
            session.add(row)
            session.flush()
            _set_points(session, row, content.point_ids, actor)
            _contribute(session, row, actor)
            audit.record_status(session, _TABLE, row.id, None, FthaStatus.DRAFT, actor)
            return row.id

    def update(self, ftha_id: int, content: FthaInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _draft(session, ftha_id)
            row.title, row.raised_risk = content.title, content.raised_risk
            _set_points(session, row, content.point_ids, actor)
            _contribute(session, row, actor)

    def suggestions(self, ftha_id: int) -> list[Suggestion]:
        """Library hazards that match the covered points and are not copied yet (SRS-HA-004)."""
        with self._sessions() as session:
            row = _row(session, ftha_id)
            limits = read_limits(session, row.program_id)
            found = [
                regions(
                    point.content.alt_m,
                    point.content.speed,
                    point.content.speed_type,
                    stall_speed_kcas=limits.stall_speed_kcas,
                    vmo_kcas=limits.vmo_kcas,
                    mmo=limits.mmo,
                    max_alt_m=limits.max_alt_m,
                )
                for point in ftha_from_row(row).points
            ]
            copied = {hazard.library_hazard_id for hazard in row.hazards}
            techniques = ftha_from_row(row).techniques
        matches = suggest(self._library.hazards(), techniques, found)
        return [item for item in matches if item.hazard.id not in copied]

    def suggestion_gaps(self, ftha_id: int) -> list[str]:
        """Why hazards of a technique may be missing from the suggestions (SRS-HA-004)."""
        ftha = self.get(ftha_id)
        gaps = []
        unnamed = sum(not point.content.technique_code for point in ftha.points)
        if unnamed:
            gaps.append(
                f"{unnamed} of {len(ftha.points)} test points have no technique, so hazards of a "
                "specific technique are not suggested for them."
            )
        covered = {name.casefold() for item in self._library.hazards() for name in item.techniques}
        missing = [name for name in ftha.techniques if name.casefold() not in covered]
        if missing:
            gaps.append(f"The hazard library has no hazards for: {', '.join(missing)}.")
        return gaps

    def add_from_library(self, ftha_id: int, hazard_ids: Sequence[int], actor: Actor) -> None:
        """Copy library hazards, so later library changes do not reach them (SRS-HA-005)."""
        library = {hazard.id: hazard for hazard in self._library.hazards()}
        with self._sessions.begin() as session:
            row = _draft(session, ftha_id)
            copied = {hazard.library_hazard_id for hazard in row.hazards}
            for hazard_id in dict.fromkeys(hazard_ids):
                if hazard_id not in library:
                    raise ValidationError("Choose hazards that are active in the library.")
                if hazard_id in copied:
                    continue
                source = library[hazard_id]
                hazard = FthaHazardRow(
                    ftha_id=row.id,
                    description=source.description,
                    causes=source.causes,
                    effects=source.effects,
                    mitigations=source.mitigations,
                    minimizing_procedures="",
                    emergency_procedures=source.emergency_procedures,
                    severity_before=int(source.severity),
                    probability_before=source.probability.value,
                    library_hazard_id=source.id,
                    library_version=source.version,
                    **audit.created(actor),
                )
                rate(hazard, read_risk_matrix(session, row.program_id))
                row.hazards.append(hazard)
            _contribute(session, row, actor)

    def add_hazard(self, ftha_id: int, content: HazardInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _draft(session, ftha_id)
            hazard = FthaHazardRow(ftha_id=row.id, **audit.created(actor))
            _fill(session, row, hazard, content)
            row.hazards.append(hazard)
            _contribute(session, row, actor)

    def update_hazard(self, hazard_id: int, content: HazardInput, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row, hazard = _draft_hazard(session, hazard_id)
            _fill(session, row, hazard, content)
            audit.mark_updated(hazard, actor)
            _contribute(session, row, actor)

    def remove_hazard(self, hazard_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row, hazard = _draft_hazard(session, hazard_id)
            row.hazards.remove(hazard)
            _contribute(session, row, actor)

    def submit(self, ftha_id: int, actor: Actor) -> None:
        """Ask for approval. Keeps a copy of the conditions the approver will see."""
        with self._sessions.begin() as session:
            row = _writable(session, ftha_id)
            check_transition(FTHA_FLOW, FthaStatus(row.status), FthaStatus.SUBMITTED)
            if problems := _submit_problems(row):
                raise ValidationError(*problems)
            for link in row.links:
                link.snapshot_json = _POINT.dump_json(point_from_row(link.point)).decode()
            _contribute(session, row, actor)
            _change_status(session, row, FthaStatus.SUBMITTED, actor)

    def approve(self, ftha_id: int, actor: Actor) -> None:
        """Approve, and make the planned points Ready (SRS-HA-011, SRS-TP-006)."""
        with self._sessions.begin() as session:
            row = _writable(session, ftha_id)
            _check_approver(actor)
            if _same_name(actor.name) in {_same_name(item.name) for item in row.contributors}:
                raise ValidationError(
                    f"{actor.name} worked on this revision, so someone else must approve it."
                )
            _change_status(session, row, FthaStatus.APPROVED, actor)
            row.approver, row.approved_at = actor.name, datetime.now(UTC)
            _move_points(session, row, [TestPointStatus.PLANNED], TestPointStatus.READY, actor)
            for link in row.links:
                # Its card can still be in a sequence, from before the analysis was revised.
                flight = coverage.open_flight(session, link.test_point_id)
                if flight is not None and link.point.status == TestPointStatus.READY:
                    reason = f"Its card is in flight {flight.flight_number}"
                    scheduled = TestPointStatus.SCHEDULED
                    change_point_status(session, link.point, scheduled, actor, reason)

    def reject(self, ftha_id: int, reason: str, actor: Actor) -> None:
        reason = reason.strip()
        if len(reason) < MIN_REASON_LENGTH:
            raise ValidationError(
                f"Give a reason of at least {MIN_REASON_LENGTH} characters for the rejection."
            )
        with self._sessions.begin() as session:
            row = _writable(session, ftha_id)
            _check_approver(actor)
            _change_status(session, row, FthaStatus.REJECTED, actor, reason)
            row.rejection_reason = reason

    def reopen(self, ftha_id: int, actor: Actor) -> None:
        """Take a rejected analysis back to Draft, to correct it."""
        with self._sessions.begin() as session:
            row = _writable(session, ftha_id)
            _change_status(session, row, FthaStatus.DRAFT, actor)
            _contribute(session, row, actor)
            session.flush()
            recalculate_open(session, row.program_id)  # the matrix may have changed meanwhile

    def revise(self, ftha_id: int, actor: Actor) -> int:
        """Start a new revision of an approved analysis, and return its ID (SRS-HA-012)."""
        with self._sessions.begin() as session:
            old = _writable(session, ftha_id)
            if not old.is_current or old.status != FthaStatus.APPROVED:
                raise ValidationError("Only the current, approved revision can be revised.")
            old.is_current = False
            new = FthaRow(
                program_id=old.program_id,
                tha_number=old.tha_number,
                revision=old.revision + 1,
                is_current=True,
                title=old.title,
                raised_risk=old.raised_risk,
                status=FthaStatus.DRAFT,
                author=actor.name,
                **audit.created(actor),
            )
            copied = (*_HAZARD_FIELDS, "library_hazard_id", "library_version")
            for hazard in old.hazards:
                values = {name: getattr(hazard, name) for name in copied}
                new.hazards.append(FthaHazardRow(**values, **audit.created(actor)))
            for link in old.links:
                new.links.append(
                    FthaPointRow(test_point_id=link.test_point_id, **audit.created(actor))
                )
            session.add(new)
            session.flush()
            _contribute(session, new, actor)
            recalculate_open(session, new.program_id)
            audit.record_status(session, _TABLE, new.id, None, FthaStatus.DRAFT, actor)
            flyable = [TestPointStatus.READY, TestPointStatus.SCHEDULED]
            _move_points(session, new, flyable, TestPointStatus.PLANNED, actor)
            return new.id


def _row(session: Session, ftha_id: int) -> FthaRow:
    row = session.get(FthaRow, ftha_id)
    if row is None:
        raise NotFoundError("This hazard analysis does not exist.")
    return row


def _writable(session: Session, ftha_id: int) -> FthaRow:
    row = _row(session, ftha_id)
    writable_program(session, row.program_id)
    return row


def _draft(session: Session, ftha_id: int) -> FthaRow:
    row = _writable(session, ftha_id)
    if row.status != FthaStatus.DRAFT:
        raise ValidationError(
            f"{coverage.tha_number(row)} rev {row.revision} is {row.status}, so it cannot change."
        )
    return row


def _draft_hazard(session: Session, hazard_id: int) -> tuple[FthaRow, FthaHazardRow]:
    hazard = session.get(FthaHazardRow, hazard_id)
    if hazard is None:
        raise NotFoundError("This hazard does not exist.")
    return _draft(session, hazard.ftha_id), hazard


def _set_points(session: Session, row: FthaRow, point_ids: Sequence[int], actor: Actor) -> None:
    linked = {link.test_point_id: link for link in row.links}
    for point_id in dict.fromkeys(point_ids):
        if point_id in linked:
            continue
        point = session.get(PointRow, point_id)
        if point is None or point.program_id != row.program_id:
            raise ValidationError("Choose test points of this program.")
        number = point_from_row(point).number
        other = coverage.current_ftha(session, point_id)
        if other is not None:
            raise ValidationError(f"{number} is already covered by {coverage.tha_number(other)}.")
        if point.status != TestPointStatus.PLANNED:
            raise ValidationError(f"{number} is {point.status}, so it cannot be added.")
        row.links.append(FthaPointRow(test_point_id=point_id, **audit.created(actor)))
    for point_id, link in linked.items():
        if point_id not in point_ids:
            row.links.remove(link)


def _fill(session: Session, row: FthaRow, hazard: FthaHazardRow, content: HazardInput) -> None:
    for name, value in content.model_dump(mode="json").items():
        setattr(hazard, name, value)
    rate(hazard, read_risk_matrix(session, row.program_id))
    if _is_higher_after(hazard):
        raise ValidationError("The risk after mitigation cannot be higher than before.")


def _is_higher_after(hazard: FthaHazardRow) -> bool:
    before, after = hazard.risk_before, hazard.risk_after
    return before is not None and after is not None and after > before


def _submit_problems(row: FthaRow) -> list[str]:
    """Everything that is still missing (SRS-HA-010)."""
    problems = []
    if not row.links:
        problems.append("Add at least one test point.")
    if not row.hazards:
        problems.append("Add at least one hazard.")
    for hazard in row.hazards:
        if not hazard.mitigations.strip():
            problems.append(f"{hazard.description}: add a mitigation.")
        if hazard.risk_before is None or hazard.risk_after is None:
            problems.append(f"{hazard.description}: rate the risk before and after mitigation.")
        elif _is_higher_after(hazard):
            problems.append(f"{hazard.description}: the risk is higher after mitigation.")
    return problems


def _contribute(session: Session, row: FthaRow, actor: Actor) -> None:
    audit.mark_updated(row, actor)
    if actor.name not in {item.name for item in row.contributors}:
        row.contributors.append(
            FthaContributorRow(ftha_id=row.id, name=actor.name, **audit.created(actor))
        )


def _check_approver(actor: Actor) -> None:
    if actor.role is not Role.APPROVER:
        raise ValidationError("Only someone acting as Approver can do this.")


def _same_name(name: str) -> str:
    """Names that differ only in capitals or spaces count as the same person."""
    return " ".join(name.split()).casefold()


def _change_status(
    session: Session, row: FthaRow, new: FthaStatus, actor: Actor, comment: str | None = None
) -> None:
    old = FthaStatus(row.status)
    check_transition(FTHA_FLOW, old, new)
    row.status = new
    audit.mark_updated(row, actor)
    audit.record_status(session, _TABLE, row.id, old, new, actor, comment)


def _move_points(
    session: Session,
    row: FthaRow,
    current: Sequence[TestPointStatus],
    new: TestPointStatus,
    actor: Actor,
) -> None:
    reason = f"{coverage.tha_number(row)} rev {row.revision} is {row.status}"
    for link in row.links:
        point = session.get_one(PointRow, link.test_point_id)
        if point.status in current:
            change_point_status(session, point, new, actor, reason)


def ftha_from_row(row: FthaRow) -> Ftha:
    hazards = tuple(_hazard(item) for item in row.hazards)
    raised = None if row.raised_risk is None else RiskLevel(row.raised_risk)
    levels = [item.risk_after for item in hazards if item.risk_after is not None]
    if raised is not None:
        levels.append(raised)
    as_submitted = row.status in (FthaStatus.SUBMITTED, FthaStatus.APPROVED)
    points = [_covered_point(link, as_submitted) for link in row.links]
    return Ftha(
        id=row.id,
        number=coverage.tha_number(row),
        revision=row.revision,
        is_current=row.is_current,
        title=row.title,
        points=tuple(sorted(points, key=lambda point: point.number)),
        hazards=hazards,
        raised_risk=raised,
        overall_risk=overall_risk(levels) if levels else None,
        status=FthaStatus(row.status),
        author=row.author,
        approver=row.approver,
        approved_at=row.approved_at,
        rejection_reason=row.rejection_reason,
    )


def _covered_point(link: FthaPointRow, as_submitted: bool) -> Point:
    point = point_from_row(link.point)
    if not as_submitted or link.snapshot_json is None:
        return point
    submitted = _POINT.validate_json(link.snapshot_json)
    return replace(submitted, status=point.status)


def _hazard(row: FthaHazardRow) -> Hazard:
    return Hazard(
        id=row.id,
        content=HazardInput.model_validate(row),
        risk_before=None if row.risk_before is None else RiskLevel(row.risk_before),
        risk_after=None if row.risk_after is None else RiskLevel(row.risk_after),
        library_hazard_id=row.library_hazard_id,
        library_version=row.library_version,
    )
