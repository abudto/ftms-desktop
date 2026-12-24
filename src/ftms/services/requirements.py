"""Flight test requirements: submit, review, return and resubmit (SRS section 3.2)."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import ConfigurationRow, ProgramRow, RequirementRow
from ftms.domain.errors import NotFoundError, ValidationError
from ftms.domain.people import Actor
from ftms.domain.statuses import REQUIREMENT_FLOW, RequirementStatus, check_transition
from ftms.domain.units import UnitSystem
from ftms.services import audit
from ftms.services.audit import AuditEntry
from ftms.services.inputs import RequirementInput
from ftms.services.limits import Conditions, limit_warnings, read_limits
from ftms.services.programs import writable_program

MIN_REASON_LENGTH = 10  # SRS-FTR-004
PLANNABLE = (RequirementStatus.ACCEPTED, RequirementStatus.PLANNED)  # SRS-FTR-007
_TABLE = RequirementRow.__tablename__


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


class RequirementService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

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
            check_configuration(session, program_id, content.configuration_id)
            last = session.scalar(
                select(func.max(RequirementRow.ftr_number)).where(
                    RequirementRow.program_id == program_id
                )
            )
            row = RequirementRow(
                program_id=program_id,
                ftr_number=(last or 0) + 1,
                **content.model_dump(),
                status=RequirementStatus.SUBMITTED,
                **audit.created(actor),
            )
            session.add(row)
            session.flush()
            audit.record_status(session, _TABLE, row.id, None, RequirementStatus.SUBMITTED, actor)
            return row.id

    def start_review(self, requirement_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            change_requirement_status(session, row, RequirementStatus.UNDER_REVIEW, actor)

    def accept(self, requirement_id: int, actor: Actor) -> None:
        with self._sessions.begin() as session:
            row = _writable_row(session, requirement_id)
            change_requirement_status(session, row, RequirementStatus.ACCEPTED, actor)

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
            if content == RequirementInput.model_validate(row):
                raise ValidationError("Change the requirement before you submit it again.")
            check_configuration(session, row.program_id, content.configuration_id)
            for name, value in content.model_dump().items():
                setattr(row, name, value)
            change_requirement_status(session, row, RequirementStatus.SUBMITTED, actor)
            row.return_reason = None  # the reason stays in the audit log

    def limit_warnings(self, program_id: int, content: RequirementInput) -> list[str]:
        """Conditions that fall outside the program limits (SRS-FTR-008)."""
        with self._sessions() as session:
            program = session.get_one(ProgramRow, program_id)
            limits = read_limits(session, program_id)
            units = UnitSystem(program.unit_system)
            return limit_warnings(_most_demanding(content), limits, units, one_point=False)


def requirement_number(number: int) -> str:
    """The ID shown to users (SRS-FTR-002)."""
    return f"FTR-{number:03d}"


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
        number=requirement_number(row.ftr_number),
        content=RequirementInput.model_validate(row),
        configuration_name=row.configuration.name if row.configuration else None,
        status=RequirementStatus(row.status),
        return_reason=row.return_reason,
        created_by=row.created_by,
        created_at=row.created_at,
    )
