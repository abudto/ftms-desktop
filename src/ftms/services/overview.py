"""Overview of one program: requirement counts and latest status changes (SRS-PRG-006)."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import AuditRow, PointRow, ProgramRow, RequirementRow
from ftms.domain.statuses import RequirementStatus
from ftms.services.requirements import requirement_number
from ftms.services.test_points import point_number


@dataclass(frozen=True)
class Activity:
    timestamp: datetime
    subject: str
    status: str
    user_name: str


@dataclass(frozen=True)
class Overview:
    requirement_counts: dict[RequirementStatus, int]  # every status, also when it is 0
    latest: list[Activity]  # newest first

    @property
    def requirement_total(self) -> int:
        return sum(self.requirement_counts.values())


class OverviewService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, program_id: int, latest: int = 8) -> Overview:
        with self._sessions() as session:
            counts = dict.fromkeys(RequirementStatus, 0)
            for status, count in session.execute(
                select(RequirementRow.status, func.count())
                .where(RequirementRow.program_id == program_id)
                .group_by(RequirementRow.status)
            ):
                counts[RequirementStatus(status)] = count
            return Overview(counts, _latest(session, program_id, latest))


def _latest(session: Session, program_id: int, limit: int) -> list[Activity]:
    is_program = and_(
        AuditRow.table_name == ProgramRow.__tablename__, AuditRow.record_id == program_id
    )
    is_requirement = and_(
        AuditRow.table_name == RequirementRow.__tablename__,
        AuditRow.record_id == RequirementRow.id,
    )
    is_point = and_(
        AuditRow.table_name == PointRow.__tablename__, AuditRow.record_id == PointRow.id
    )
    rows = session.execute(
        select(AuditRow, RequirementRow, PointRow)
        .outerjoin(RequirementRow, is_requirement)
        .outerjoin(PointRow, is_point)
        .where(
            or_(
                is_program,
                RequirementRow.program_id == program_id,
                PointRow.program_id == program_id,
            )
        )
        .order_by(AuditRow.id.desc())
        .limit(limit)
    )
    return [
        Activity(entry.timestamp_utc, _subject(ftr, point), entry.new_value, entry.user_name)
        for entry, ftr, point in rows
    ]


def _subject(ftr: RequirementRow | None, point: PointRow | None) -> str:
    if ftr is not None:
        return f"{requirement_number(ftr.ftr_number)}: {ftr.title}"
    if point is not None:
        return f"{point_number(point.technique_code, point.tp_number)}: {point.title}"
    return "Program"
