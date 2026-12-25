"""Flight test requirements: submit, review, return and resubmit (SRS section 3.2)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import (
    AuditRow,
    ConfigurationRow,
    CounterRow,
    ProgramRow,
    RequirementRow,
)
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.requirements import Discipline
from ftms.domain.statuses import (
    REQUIREMENT_FLOW,
    RequirementStatus,
    check_transition,
    combined_status,
)
from ftms.domain.units import UnitSystem
from ftms.services import audit
from ftms.services.audit import AuditEntry
from ftms.services.inputs import PointContent, PointInput, RequirementInput
from ftms.services.limits import Conditions, limit_warnings, read_limits
from ftms.services.numbers import checked_short_name, requirement_number
from ftms.services.programs import writable_program

if TYPE_CHECKING:
    from ftms.services.test_points import PointService

MIN_REASON_LENGTH = 10  # SRS-FTR-004
PLANNABLE = (RequirementStatus.ACCEPTED, RequirementStatus.PLANNED)  # SRS-FTR-007
_TABLE = RequirementRow.__tablename__
_DELETED = "FTR"  # the counter that keeps the highest number of a deleted requirement


@dataclass(frozen=True)
class Requirement:
    id: int
    number: str
    content: RequirementInput
    configuration_name: str | None
    status: RequirementStatus
    return_reason: str | None
    created_by: str
    created_at: datetime
    document: str | None  # the document it was imported from, and its ID in there
    reference: str | None
    short_name: str | None
    proposed_points: tuple[PointContent, ...]

    @property
    def source(self) -> str | None:
        return f"{self.reference}, {self.document}" if self.document else None


@dataclass(frozen=True)
class RequirementGroup:
    """An imported document with its tests, or one typed requirement (SRS-FTR-013)."""

    document: str | None
    tests: tuple[Requirement, ...]

    @property
    def number(self) -> str:
        """The ID of the document, or of the typed requirement."""
        return self.tests[0].short_name or self.tests[0].number

    @property
    def status(self) -> RequirementStatus:
        return combined_status(test.status for test in self.tests)


@dataclass(frozen=True)
class ImportedRequirement:
    """A requirement from a document, with the test points it proposes (SRS-FTR-010)."""

    document: str
    short_name: str  # the ID the document gets in the app, such as FTR-PERF-TC
    test_number: int
    reference: str
    content: RequirementInput
    points: tuple[PointContent, ...]


class RequirementService:
    def __init__(self, sessions: sessionmaker[Session], points: "PointService") -> None:
        self._sessions = sessions
        self._points = points

    def find(self, program_id: int, status: RequirementStatus | None = None) -> list[Requirement]:
        query = select(RequirementRow).where(RequirementRow.program_id == program_id)
        if status is not None:
            query = query.where(RequirementRow.status == status)
        with self._sessions() as session:
            rows = session.scalars(query.order_by(RequirementRow.ftr_number))
            return [_requirement(row) for row in rows]

    def plannable(self, program_id: int) -> list[Requirement]:
        """The requirements that can have test points."""
        return [item for item in self.find(program_id) if item.status in PLANNABLE]

    def get(self, requirement_id: int) -> Requirement:
        with self._sessions() as session:
            return _requirement(_row(session, requirement_id))

    def history(self, requirement_id: int) -> list[AuditEntry]:
        with self._sessions() as session:
            return audit.history(session, _TABLE, requirement_id)

    def submit(self, program_id: int, content: RequirementInput, actor: Actor) -> int:
        """Store a new requirement with the next free number, and return its ID."""
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            return _add(session, program_id, content, actor)

    def submit_imported(
        self, program_id: int, items: Sequence[ImportedRequirement], actor: Actor
    ) -> list[int]:
        """Store requirements from a document, all or none, and return their IDs."""
        if not items:
            raise ValidationError("Choose at least one test to import.")
        with self._sessions.begin() as session:
            writable_program(session, program_id)
            ids = []
            for item in items:
                number = _imported(session, program_id).get((item.document, item.reference))
                if number is not None:
                    raise ValidationError(
                        f"{item.reference} of {item.document} is already in this program as "
                        f"{number}."
                    )
                _check_short_name(session, program_id, item)
                ids.append(_add(session, program_id, item.content, actor, item))
            return ids

    def disciplines(self) -> list[str]:
        """The disciplines to offer: the starting ones, and those used before (SRS-FTR-001)."""
        with self._sessions() as session:
            return _disciplines(session)

    def imported(self, program_id: int) -> dict[tuple[str, str], str]:
        """The requirement number for each document and ID that was imported."""
        with self._sessions() as session:
            return _imported(session, program_id)

    def document_names(self, program_id: int) -> dict[str, str]:
        """The short name of each imported document."""
        with self._sessions() as session:
            return _document_names(session, program_id)

    def start_review(self, requirement_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            change_requirement_status(session, row, RequirementStatus.UNDER_REVIEW, actor)

    def accept(self, requirement_id: int, actor: Actor) -> None:
        """Accept a requirement and create the points it proposes (SRS-FTR-012)."""
        with self._sessions.begin() as session:
            self._accept(session, _writable_row(session, requirement_id), actor)

    def start_document_review(self, program_id: int, document: str, actor: Actor) -> None:
        """Start the review of every Submitted test of a document (SRS-FTR-014)."""
        with self._sessions.begin() as session:
            for row in _tests(session, program_id, document, RequirementStatus.SUBMITTED):
                change_requirement_status(session, row, RequirementStatus.UNDER_REVIEW, actor)

    def accept_document(self, program_id: int, document: str, actor: Actor) -> None:
        """Accept every test of a document that is under review, or none (SRS-FTR-014)."""
        with self._sessions.begin() as session:
            for row in _tests(session, program_id, document, RequirementStatus.UNDER_REVIEW):
                self._accept(session, row, actor)

    def _accept(self, session: Session, row: RequirementRow, actor: Actor) -> None:
        change_requirement_status(session, row, RequirementStatus.ACCEPTED, actor)
        points = [
            PointInput.model_validate({**values, "requirement_ids": (row.id,)})
            for values in row.proposed_points or ()
        ]
        row.proposed_points = None
        self._points.add(session, row.program_id, points, actor)

    def return_to_requester(self, requirement_id: int, reason: str, actor: Actor) -> None:
        reason = reason.strip()
        if len(reason) < MIN_REASON_LENGTH:
            raise ValidationError(
                f"Give a reason of at least {MIN_REASON_LENGTH} characters for the return."
            )
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            change_requirement_status(session, row, RequirementStatus.RETURNED, actor, reason)
            row.return_reason = reason

    def resubmit(self, requirement_id: int, content: RequirementInput, actor: Actor) -> None:
        """Save the edits to a returned requirement and submit it again (SRS-FTR-003)."""
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            check_transition(
                REQUIREMENT_FLOW, RequirementStatus(row.status), RequirementStatus.SUBMITTED
            )
            if not _write_content(session, row, content):
                raise ValidationError("Change the requirement before you submit it again.")
            change_requirement_status(session, row, RequirementStatus.SUBMITTED, actor)
            row.return_reason = None  # the reason stays in the audit log

    def update(self, requirement_id: int, content: RequirementInput, actor: Actor) -> None:
        """Edit a requirement before its review starts (SRS-FTR-015)."""
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            _check_submitted(row, "edited")
            if changed := _write_content(session, row, content):
                audit.mark_updated(row, actor)
                audit.record_edit(session, _TABLE, row.id, changed, actor)

    def delete(self, requirement_id: int, actor: Actor) -> None:
        """Delete a requirement before its review starts (SRS-FTR-016)."""
        with self._sessions.begin() as session:
            _delete(session, _writable_row(session, requirement_id), actor)

    def delete_document(self, program_id: int, document: str, actor: Actor) -> None:
        """Delete a document with all its tests, or nothing (SRS-FTR-016)."""
        with self._sessions.begin() as session:
            for row in _tests(session, program_id, document):
                _delete(session, row, actor)

    def limit_warnings(self, program_id: int, content: RequirementInput) -> list[str]:
        """Conditions that fall outside the program limits (SRS-FTR-008)."""
        with self._sessions() as session:
            program = session.get_one(ProgramRow, program_id)
            limits = read_limits(session, program_id)
            units = UnitSystem(program.unit_system)
            return limit_warnings(_most_demanding(content), limits, units, one_point=False)


def group_by_document(requirements: Iterable[Requirement]) -> list[RequirementGroup]:
    """Put the tests of each document together, in the order of the first one."""
    groups: dict[str | int, list[Requirement]] = {}
    for item in requirements:
        groups.setdefault(item.document or item.id, []).append(item)
    return [RequirementGroup(tests[0].document, tuple(tests)) for tests in groups.values()]


def _disciplines(session: Session) -> list[str]:
    names = {item.casefold(): item.value for item in Discipline}
    for used in session.scalars(select(RequirementRow.discipline).distinct()):
        names.setdefault(used.casefold(), used)
    return sorted(names.values(), key=str.casefold)


def _with_known_discipline(session: Session, content: RequirementInput) -> RequirementInput:
    """Use the spelling that is already in the list."""
    typed = " ".join(content.discipline.split())
    known = {name.casefold(): name for name in _disciplines(session)}
    return content.model_copy(update={"discipline": known.get(typed.casefold(), typed)})


def _add(
    session: Session,
    program_id: int,
    content: RequirementInput,
    actor: Actor,
    source: ImportedRequirement | None = None,
) -> int:
    check_configuration(session, program_id, content.configuration_id)
    content = _with_known_discipline(session, content)
    row = RequirementRow(
        id=_next_id(session),
        program_id=program_id,
        ftr_number=_next_number(session, program_id),
        **content.model_dump(),
        source_document=source.document if source else "",
        source_ref=source.reference if source else "",
        short_name=checked_short_name(source.short_name) if source else "",
        test_number=source.test_number if source else None,
        proposed_points=[point.model_dump(mode="json") for point in source.points]
        if source
        else None,
        status=RequirementStatus.SUBMITTED,
        **audit.created(actor),
    )
    session.add(row)
    session.flush()
    comment = f"Imported from {source.document}, {source.reference}" if source else None
    audit.record_status(session, _TABLE, row.id, None, RequirementStatus.SUBMITTED, actor, comment)
    return row.id


def _next_id(session: Session) -> int:
    """Skip the IDs of deleted rows, because the audit log still refers to them."""
    used = session.scalar(select(func.max(RequirementRow.id))) or 0
    logged = select(func.max(AuditRow.record_id)).where(AuditRow.table_name == _TABLE)
    return max(used, session.scalar(logged) or 0) + 1


def _next_number(session: Session, program_id: int) -> int:
    """Count up, also past deleted requirements, so an ID is never reused (SRS-FTR-002)."""
    last = session.scalar(
        select(func.max(RequirementRow.ftr_number)).where(RequirementRow.program_id == program_id)
    )
    deleted = session.get(CounterRow, (program_id, _DELETED))
    return max(last or 0, deleted.last_number if deleted else 0) + 1


def _write_content(session: Session, row: RequirementRow, content: RequirementInput) -> list[str]:
    """Write the new content, and return the titles of the fields that changed."""
    check_configuration(session, row.program_id, content.configuration_id)
    content = _with_known_discipline(session, content)
    old = RequirementInput.model_validate(row)
    changed = [name for name in RequirementInput.model_fields if _differs(old, content, name)]
    for name in changed:
        setattr(row, name, getattr(content, name))
    return [RequirementInput.model_fields[name].title or name for name in changed]


def _differs(old: RequirementInput, new: RequirementInput, name: str) -> bool:
    return bool(getattr(old, name) != getattr(new, name))


def _check_submitted(row: RequirementRow, action: str) -> None:
    if row.status != RequirementStatus.SUBMITTED:
        raise ValidationError(
            f"{requirement_number(row)} is {row.status}, so it cannot be {action}. "
            "This is possible only before its review starts."
        )


def _delete(session: Session, row: RequirementRow, actor: Actor) -> None:
    _check_submitted(row, "deleted")
    number = requirement_number(row)
    comment = f"{number}: {row.title}"
    audit.record_status(session, _TABLE, row.id, row.status, "Deleted", actor, comment)
    if not row.short_name:
        counter = session.get(CounterRow, (row.program_id, _DELETED))
        if counter is None:
            counter = CounterRow(
                program_id=row.program_id,
                number_prefix=_DELETED,
                last_number=0,
                **audit.created(actor),
            )
            session.add(counter)
        counter.last_number = max(counter.last_number, row.ftr_number)
        audit.mark_updated(counter, actor)
    session.delete(row)


def _tests(
    session: Session, program_id: int, document: str, status: RequirementStatus | None = None
) -> list[RequirementRow]:
    """The tests of a document, all of them or those with one status."""
    writable_program(session, program_id)
    query = select(RequirementRow).where(
        RequirementRow.program_id == program_id,
        RequirementRow.source_document == document,
    )
    if status is not None:
        query = query.where(RequirementRow.status == status)
    rows = list(session.scalars(query.order_by(RequirementRow.ftr_number)))
    if not rows:
        with_status = f" with status {status}" if status else ""
        raise ValidationError(f"{document} has no tests{with_status}.")
    return rows


def _document_names(session: Session, program_id: int) -> dict[str, str]:
    rows = session.execute(
        select(RequirementRow.source_document, RequirementRow.short_name)
        .where(RequirementRow.program_id == program_id, RequirementRow.source_document != "")
        .distinct()
    )
    return {document: name for document, name in rows}


def _check_short_name(session: Session, program_id: int, item: ImportedRequirement) -> None:
    """A document has one short name, and no other document has the same (SRS-FTR-010)."""
    name = checked_short_name(item.short_name)
    names = _document_names(session, program_id)
    if names.get(item.document, name) != name:
        raise ValidationError(f"{item.document} is {names[item.document]} in this program.")
    for document, other in names.items():
        if other == name and document != item.document:
            raise ValidationError(
                f"{document} already has the requirement ID {name}. Choose another one."
            )


def _imported(session: Session, program_id: int) -> dict[tuple[str, str], str]:
    rows = session.scalars(
        select(RequirementRow).where(
            RequirementRow.program_id == program_id, RequirementRow.source_ref != ""
        )
    )
    return {(row.source_document, row.source_ref): requirement_number(row) for row in rows}


def _most_demanding(content: RequirementInput) -> Conditions:
    """The highest value given: a range may have only its lower end filled in."""
    return Conditions(
        content.alt_min_m if content.alt_max_m is None else content.alt_max_m,
        content.speed_min if content.speed_max is None else content.speed_max,
        content.speed_type,
        content.weight_kg,
        content.cg_pct_mac,
    )


def _row(session: Session, requirement_id: int) -> RequirementRow:
    row = session.get(RequirementRow, requirement_id)
    if row is None:
        raise NotFoundError("This requirement does not exist.")
    return row


def _writable_row(session: Session, requirement_id: int) -> RequirementRow:
    row = _row(session, requirement_id)
    writable_program(session, row.program_id)
    return row


def change_requirement_status(
    session: Session,
    row: RequirementRow,
    new: RequirementStatus,
    actor: Actor,
    comment: str | None = None,
) -> None:
    old = RequirementStatus(row.status)
    check_transition(REQUIREMENT_FLOW, old, new)
    row.status = new
    audit.mark_updated(row, actor)
    audit.record_status(session, _TABLE, row.id, old, new, actor, comment)


def check_configuration(session: Session, program_id: int, configuration_id: int | None) -> None:
    if configuration_id is None:
        return
    row = session.get(ConfigurationRow, configuration_id)
    if row is None or row.program_id != program_id:
        raise ValidationError("Choose a configuration of this program.")


def _requirement(row: RequirementRow) -> Requirement:
    return Requirement(
        id=row.id,
        number=requirement_number(row),
        content=RequirementInput.model_validate(row),
        configuration_name=row.configuration.name if row.configuration else None,
        status=RequirementStatus(row.status),
        return_reason=row.return_reason,
        created_by=row.created_by,
        created_at=row.created_at,
        document=row.source_document or None,
        reference=row.source_ref or None,
        short_name=row.short_name or None,
        proposed_points=tuple(
            PointContent.model_validate(values) for values in row.proposed_points or ()
        ),
    )
