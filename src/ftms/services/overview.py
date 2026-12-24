"""Overview of one program: requirement counts and latest status changes (SRS-PRG-006)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from ftms.data.program_models import AuditRow, FlightRow, FthaRow, PointRow, RequirementRow
from ftms.domain.statuses import RequirementStatus, combined_status
from ftms.services.coverage import tha_number
from ftms.services.numbers import point_number, requirement_number

# The records shown under latest activity, and how each one is named.
_SUBJECTS: dict[Any, Callable[[Any], str]] = {
    RequirementRow: lambda row: f"{requirement_number(row)}: {row.title}",
    PointRow: lambda row: f"{point_number(row)}: {row.title}",
    FthaRow: lambda row: f"{tha_number(row)} rev {row.revision}: {row.title}",
    FlightRow: lambda row: f"Flight {row.flight_number}",
}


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
            groups: dict[str | int, list[RequirementStatus]] = {}
            for row_id, document, status in session.execute(
                select(
                    RequirementRow.id, RequirementRow.source_document, RequirementRow.status
                ).where(RequirementRow.program_id == program_id)
            ):
                groups.setdefault(document or row_id, []).append(RequirementStatus(status))
            counts = dict.fromkeys(RequirementStatus, 0)
            for statuses in groups.values():
                counts[combined_status(statuses)] += 1
            return Overview(counts, _latest(session, program_id, latest))


def _latest(session: Session, program_id: int, limit: int) -> list[Activity]:
    of_program = [(AuditRow.table_name == "program") & (AuditRow.record_id == program_id)]
    for table in _SUBJECTS:
        ids = select(table.id).where(table.program_id == program_id)
        of_program.append(
            (AuditRow.table_name == table.__tablename__) & AuditRow.record_id.in_(ids)
        )
    rows = session.scalars(
        select(AuditRow).where(or_(*of_program)).order_by(AuditRow.id.desc()).limit(limit)
    )
    return [
        Activity(row.timestamp_utc, _subject(session, row), row.new_value, row.user_name)
        for row in rows
    ]


def _subject(session: Session, entry: AuditRow) -> str:
    for table, name in _SUBJECTS.items():
        if table.__tablename__ == entry.table_name:
            return name(session.get_one(table, entry.record_id))
    return "Program"
