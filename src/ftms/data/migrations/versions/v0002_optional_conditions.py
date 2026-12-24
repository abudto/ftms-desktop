"""Test conditions of a requirement may be left empty (SRS-FTR-001)."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    numbers = ("alt_min_m", "alt_max_m", "speed_min", "speed_max", "weight_kg", "cg_pct_mac")
    with op.batch_alter_table("flight_test_requirement") as table:
        for name in numbers:
            table.alter_column(name, existing_type=sa.Float(), nullable=True)
        table.alter_column("configuration_id", existing_type=sa.Integer(), nullable=True)
