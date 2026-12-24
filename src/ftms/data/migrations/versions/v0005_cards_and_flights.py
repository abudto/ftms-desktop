"""Test cards, prerequisites, flights with their sequence, and the flight log."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column[Any]]:
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
    ]


def _texts(*names: str) -> list[sa.Column[str]]:
    return [sa.Column(name, sa.String(), nullable=False) for name in names]


def upgrade() -> None:
    op.create_table(
        "test_card",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("card_number", sa.Integer(), nullable=False),
        sa.Column(
            "test_point_id",
            sa.Integer(),
            sa.ForeignKey("test_point.id"),
            nullable=False,
            unique=True,
        ),
        *_texts("tolerances", "procedure_steps", "data_to_record", "limits", "abort_criteria"),
        *_stamps(),
        sa.UniqueConstraint("program_id", "card_number"),
    )
    op.create_table(
        "test_point_prerequisite",
        sa.Column("test_point_id", sa.Integer(), sa.ForeignKey("test_point.id"), primary_key=True),
        sa.Column(
            "requires_test_point_id", sa.Integer(), sa.ForeignKey("test_point.id"), primary_key=True
        ),
        *_stamps(),
    )
    op.create_table(
        "flight",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), nullable=False),
        sa.Column("flight_number", sa.String(), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column(
            "configuration_id", sa.Integer(), sa.ForeignKey("configuration.id"), nullable=True
        ),
        *_texts("pilot", "copilot", "fte", "status"),
        sa.Column("buildup_ack", sa.String(), nullable=True),
        sa.Column("buildup_ack_by", sa.String(), nullable=True),
        sa.Column("takeoff_weight_kg", sa.Float(), nullable=True),
        sa.Column("fuel_kg", sa.Float(), nullable=True),
        sa.Column("takeoff_utc", sa.DateTime(), nullable=True),
        sa.Column("landing_utc", sa.DateTime(), nullable=True),
        *_texts("debrief_summary"),
        *_stamps(),
        sa.UniqueConstraint("program_id", "flight_number"),
    )
    op.create_table(
        "flight_test_card",
        sa.Column("flight_id", sa.Integer(), sa.ForeignKey("flight.id"), primary_key=True),
        sa.Column("test_card_id", sa.Integer(), sa.ForeignKey("test_card.id"), primary_key=True),
        sa.Column("sequence_order", sa.Integer(), nullable=False),
        *_stamps(),
    )
    op.create_table(
        "test_point_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("flight_id", sa.Integer(), nullable=False),
        sa.Column("test_card_id", sa.Integer(), nullable=False),
        *_texts("result"),
        sa.Column("on_condition_start_utc", sa.DateTime(), nullable=True),
        sa.Column("on_condition_end_utc", sa.DateTime(), nullable=True),
        *_texts("pilot_comments", "fte_comments", "anomalies", "snapshot_json"),
        *_stamps(),
        sa.ForeignKeyConstraint(
            ["flight_id", "test_card_id"],
            ["flight_test_card.flight_id", "flight_test_card.test_card_id"],
            name="fk_test_point_log_flight_test_card",
        ),
        sa.UniqueConstraint("flight_id", "test_card_id"),
    )
    op.create_table(
        "flight_log_entry",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("flight_id", sa.Integer(), sa.ForeignKey("flight.id"), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(), nullable=False),
        *_texts("text"),
        *_stamps(),
    )
