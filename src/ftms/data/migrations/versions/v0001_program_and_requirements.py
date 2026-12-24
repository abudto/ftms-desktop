"""Programs, limits, configurations, risk matrix, requirements and audit log."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column[Any]]:
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
    ]


def _required(type_: type[sa.types.TypeEngine[Any]], *names: str) -> list[sa.Column[Any]]:
    return [sa.Column(name, type_(), nullable=False) for name in names]


def upgrade() -> None:
    op.create_table(
        "program",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_required(sa.String, "name", "aircraft_type", "aircraft_serial"),
        *_required(sa.String, "description", "objectives", "unit_system"),
        *_required(sa.Boolean, "archived"),
        *_stamps(),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "configuration",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        *_required(sa.String, "name", "description"),
        *_stamps(),
        sa.UniqueConstraint("program_id", "name"),
    )
    op.create_table(
        "program_limits",
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), primary_key=True),
        *[
            sa.Column(name, sa.Float(), nullable=True)
            for name in (
                "vmo_kcas",
                "mmo",
                "max_alt_m",
                "min_weight_kg",
                "max_weight_kg",
                "cg_fwd_pct_mac",
                "cg_aft_pct_mac",
                "nz_min",
                "nz_max",
            )
        ],
        *_stamps(),
    )
    op.create_table(
        "risk_matrix_cell",
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), primary_key=True),
        sa.Column("severity", sa.Integer(), primary_key=True),
        sa.Column("probability", sa.String(), primary_key=True),
        *_required(sa.Integer, "risk_level"),
        *_stamps(),
    )
    op.create_table(
        "flight_test_requirement",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        *_required(sa.Integer, "ftr_number"),
        *_required(sa.String, "title", "discipline", "requester", "objective", "parameters"),
        *_required(sa.Float, "alt_min_m", "alt_max_m", "speed_min", "speed_max"),
        *_required(sa.String, "speed_type"),
        *_required(sa.Float, "weight_kg", "cg_pct_mac"),
        sa.Column(
            "configuration_id", sa.Integer(), sa.ForeignKey("configuration.id"), nullable=False
        ),
        *_required(sa.String, "success_criteria", "priority", "cert_reference", "status"),
        sa.Column("return_reason", sa.String(), nullable=True),
        *_stamps(),
        sa.UniqueConstraint("program_id", "ftr_number"),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_required(sa.String, "table_name"),
        *_required(sa.Integer, "record_id"),
        *_required(sa.String, "field"),
        sa.Column("old_value", sa.String(), nullable=True),
        *_required(sa.String, "new_value", "user_name", "user_role"),
        *_required(sa.DateTime, "timestamp_utc"),
        sa.Column("comment", sa.String(), nullable=True),
    )
