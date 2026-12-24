"""Record stamps and the audit log (SRS-DATA-001, SRS-DATA-002)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ftms.data.program_models import AuditRow, Stamped
from ftms.domain.people import Actor


@dataclass(frozen=True)
class AuditEntry:
    old_value: str | None
    new_value: str
    user_name: str
    user_role: str
    timestamp: datetime
    comment: str | None


def created(actor: Actor) -> dict[str, object]:
    """Stamp values for a new row."""
    now = datetime.now(UTC)
    return {
        "created_at": now,
        "created_by": actor.name,
        "updated_at": now,
        "updated_by": actor.name,
    }


def mark_updated(row: Stamped, actor: Actor) -> None:
    row.updated_at = datetime.now(UTC)
    row.updated_by = actor.name


def record_status(
    session: Session,
    table: str,
    record_id: int,
    old: str | None,
    new: str,
    actor: Actor,
    comment: str | None = None,
) -> None:
    _record(session, table, record_id, "status", old, new, actor, comment)


def record_edit(
    session: Session, table: str, record_id: int, fields: Iterable[str], actor: Actor
) -> None:
    """Which fields of a record were changed, without a change of status (SRS-FTR-015)."""
    comment = f"Changed: {', '.join(fields)}"
    _record(session, table, record_id, "content", None, "Edited", actor, comment)


def _record(
    session: Session,
    table: str,
    record_id: int,
    field: str,
    old: str | None,
    new: str,
    actor: Actor,
    comment: str | None,
) -> None:
    session.add(
        AuditRow(
            table_name=table,
            record_id=record_id,
            field=field,
            old_value=old,
            new_value=new,
            user_name=actor.name,
            user_role=actor.role,
            timestamp_utc=datetime.now(UTC),
            comment=comment,
        )
    )


def history(session: Session, table: str, record_id: int) -> list[AuditEntry]:
    """Status changes and edits of one record, oldest first."""
    rows = session.scalars(
        select(AuditRow)
        .where(AuditRow.table_name == table, AuditRow.record_id == record_id)
        .order_by(AuditRow.id)
    )
    return [
        AuditEntry(
            row.old_value,
            row.new_value,
            row.user_name,
            row.user_role,
            row.timestamp_utc,
            row.comment,
        )
        for row in rows
    ]


def format_utc(moment: datetime) -> str:
    """Display text in UTC, labelled Z (SRS-DATA-003)."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%MZ")
