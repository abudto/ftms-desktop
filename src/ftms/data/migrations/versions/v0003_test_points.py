"""Test points, their links to requirements and the counter for their IDs."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column[Any]]:
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "test_point",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("technique_code", sa.String(), nullable=False),
        sa.Column("tp_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("alt_m", sa.Float(), nullable=True),
        sa.Column("speed", sa.Float(), nullable=True),
        sa.Column("speed_type", sa.String(), nullable=False),
        sa.Column("weight_kg", sa.Float(), nullable=True),
        sa.Column("weight_label", sa.String(), nullable=True),
        sa.Column("cg_pct_mac", sa.Float(), nullable=True),
        sa.Column("cg_label", sa.String(), nullable=True),
        sa.Column(
            "configuration_id", sa.Integer(), sa.ForeignKey("configuration.id"), nullable=True
        ),
        sa.Column("data_requirements", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("runs_required", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        *_stamps(),
        sa.UniqueConstraint("program_id", "technique_code", "tp_number"),
        sqlite_autoincrement=True,  # a deleted point's audit records must never match a new one
    )
    op.create_table(
        "test_point_requirement",
        sa.Column("test_point_id", sa.Integer(), sa.ForeignKey("test_point.id"), primary_key=True),
        sa.Column(
            "requirement_id",
            sa.Integer(),
            sa.ForeignKey("flight_test_requirement.id"),
            primary_key=True,
        ),
        *_stamps(),
    )
    op.create_table(
        "test_point_counter",
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), primary_key=True),
        sa.Column("technique_code", sa.String(), primary_key=True),
        sa.Column("last_number", sa.Integer(), nullable=False),
        *_stamps(),
    )
