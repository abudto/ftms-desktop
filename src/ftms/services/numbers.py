"""The IDs shown to users for requirements and test points (SRS-FTR-002, SRS-TP-002)."""

import re

from ftms.data.program_models import PointRow, RequirementRow
from ftms.domain.errors import ValidationError

MAX_SHORT_NAME = 24
_SHORT_NAME = re.compile(r"[A-Z][A-Z0-9]*(-[A-Z0-9]+)*")
_REVISION = re.compile(r"\s*\(.*?\)|\s+rev\b.*", re.IGNORECASE)


def requirement_number(row: RequirementRow) -> str:
    if row.short_name:
        return imported_number(row.short_name, row.test_number or 0)
    return f"FTR-{row.ftr_number:03d}"


def imported_number(short_name: str, number: int) -> str:
    """The ID of a test in an imported document, for example FTR-PERF-TC-TP-001."""
    return f"{short_name}-TP-{number:03d}"


def point_number(row: PointRow) -> str:
    return f"{row.number_prefix}-{row.tp_number:02d}"


def short_name(document_id: str) -> str:
    """The requirement ID to propose for a document: its ID without revision and numbers."""
    parts = re.split(r"[^A-Z0-9]+", _REVISION.sub("", document_id).upper())
    return "-".join(part for part in parts if part and part != "TP" and not part.isdigit())


def checked_short_name(value: str) -> str:
    name = value.strip().upper()
    if not _SHORT_NAME.fullmatch(name) or len(name) > MAX_SHORT_NAME:
        raise ValidationError(
            "The requirement ID must start with a letter and have only letters, numbers and "
            f"single hyphens, up to {MAX_SHORT_NAME} characters. For example: FTR-PERF-TC."
        )
    return name
