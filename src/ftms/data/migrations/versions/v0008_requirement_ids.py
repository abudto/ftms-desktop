"""IDs of imported tests and of test points come from their requirement.

Existing points keep their ID: its first part, the technique code, becomes the prefix.
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("test_point", "test_point_counter"):
        op.execute(f"ALTER TABLE {table} RENAME COLUMN technique_code TO number_prefix")
    op.add_column(
        "test_point",
        sa.Column("technique_code", sa.String(), nullable=False, server_default=""),
    )
    op.execute("UPDATE test_point SET technique_code = number_prefix")

    op.add_column(
        "flight_test_requirement",
        sa.Column("short_name", sa.String(), nullable=False, server_default=""),
    )
    op.add_column("flight_test_requirement", sa.Column("test_number", sa.Integer(), nullable=True))
    _name_imported_tests()


def _name_imported_tests() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, program_id, source_document, source_ref FROM flight_test_requirement"
            " WHERE source_document != '' ORDER BY program_id, ftr_number"
        )
    ).all()
    names: dict[tuple[int, str], str] = {}
    numbers: dict[tuple[int, str], list[int]] = {}
    for row_id, program_id, document, reference in rows:
        key = (program_id, document)
        if key not in names:
            taken = {name for (program, _), name in names.items() if program == program_id}
            names[key] = _free_name(document, taken)
        # The number in the ID of the test, such as 5 in FTR-PERF-005, or else the next free one.
        used = numbers.setdefault(key, [])
        found = re.search(r"\d+$", reference)
        number = int(found[0]) if found else 0
        if not number or number in used:
            number = max(used, default=0) + 1
        used.append(number)
        connection.execute(
            sa.text(
                "UPDATE flight_test_requirement SET short_name = :name, test_number = :number"
                " WHERE id = :id"
            ),
            {"name": names[key], "number": number, "id": row_id},
        )


def _free_name(document: str, taken: set[str]) -> str:
    parts = re.split(r"[^A-Z0-9]+", re.sub(r"\(.*?\)", "", document).upper())
    kept = [part for part in parts if part and part != "TP" and not part.isdigit()]
    name = "-".join(kept) or "FTR-DOC"
    choices = [name, *(f"{name}-{number}" for number in range(2, len(taken) + 3))]
    return next(choice for choice in choices if choice not in taken)
