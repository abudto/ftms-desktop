"""Hazard analyses with their points and hazards, and the stall speed limit."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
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
    op.add_column("program_limits", sa.Column("stall_speed_kcas", sa.Float(), nullable=True))
    op.create_table(
        "ftha",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("tha_number", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("technique_code", sa.String(), nullable=False),
        sa.Column("raised_risk", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("author", sa.String(), nullable=False),
        sa.Column("approver", sa.String(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.String(), nullable=True),
        *_stamps(),
        sa.UniqueConstraint("program_id", "tha_number", "revision"),
    )
    op.create_table(
        "ftha_contributor",
        sa.Column("ftha_id", sa.Integer(), sa.ForeignKey("ftha.id"), primary_key=True),
        sa.Column("name", sa.String(), primary_key=True),
        *_stamps(),
    )
    op.create_table(
        "ftha_test_point",
        sa.Column("ftha_id", sa.Integer(), sa.ForeignKey("ftha.id"), primary_key=True),
        sa.Column("test_point_id", sa.Integer(), sa.ForeignKey("test_point.id"), primary_key=True),
        sa.Column("snapshot_json", sa.String(), nullable=True),
        *_stamps(),
    )
    op.create_table(
        "ftha_hazard",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ftha_id", sa.Integer(), sa.ForeignKey("ftha.id"), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("causes", sa.String(), nullable=False),
        sa.Column("effects", sa.String(), nullable=False),
        sa.Column("mitigations", sa.String(), nullable=False),
        sa.Column("minimizing_procedures", sa.String(), nullable=False),
        sa.Column("emergency_procedures", sa.String(), nullable=False),
        sa.Column("severity_before", sa.Integer(), nullable=True),
        sa.Column("probability_before", sa.String(), nullable=True),
        sa.Column("risk_before", sa.Integer(), nullable=True),
        sa.Column("severity_after", sa.Integer(), nullable=True),
        sa.Column("probability_after", sa.String(), nullable=True),
        sa.Column("risk_after", sa.Integer(), nullable=True),
        sa.Column("library_hazard_id", sa.Integer(), nullable=True),
        sa.Column("library_version", sa.Integer(), nullable=True),
        *_stamps(),
    )
