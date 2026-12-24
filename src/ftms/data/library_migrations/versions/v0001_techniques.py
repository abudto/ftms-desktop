"""Test techniques, with the starter list."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    technique = op.create_table(
        "technique",
        sa.Column("code", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
    )
    op.bulk_insert(
        technique,
        [
            {"code": code, "name": name, "description": description}
            for code, name, description in (
                ("STALL", "Stall", "Stall speeds and stall characteristics"),
                ("ACCEL", "Level acceleration", "Specific excess power in level flight"),
                ("CLIMB", "Climb and sawtooth climb", "Rate of climb and best climb speeds"),
                ("TO", "Takeoff performance", "Takeoff speeds and distances"),
                ("LDG", "Landing performance", "Landing speeds and distances"),
                ("LEVEL", "Level flight performance", "Speed and power in steady level flight"),
                ("SYS", "Systems check", "Function of a system on the ground or in flight"),
            )
        ],
    )
