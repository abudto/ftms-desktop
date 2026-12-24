"""Aircraft become a shared list. The aircraft typed into each program moves there."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

_STAMPS = "created_at, created_by, updated_at, updated_by"


def upgrade() -> None:
    op.create_table(
        "aircraft",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("aircraft_type", sa.String(), nullable=False),
        sa.Column("registration", sa.String(), nullable=False),
        sa.Column("serial_number", sa.String(), nullable=False),
        sa.Column("max_weight_kg", sa.Float(), nullable=True),
        sa.Column("fuel_capacity_kg", sa.Float(), nullable=True),
        sa.Column("notes", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
        sa.UniqueConstraint("aircraft_type", "registration"),
    )
    op.create_table(
        "program_aircraft",
        sa.Column("program_id", sa.Integer(), sa.ForeignKey("program.id"), primary_key=True),
        sa.Column("aircraft_id", sa.Integer(), sa.ForeignKey("aircraft.id"), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
    )
    # Programs that name the same aircraft share it. The first program gives the stamps.
    op.execute(
        "INSERT INTO aircraft"
        f" (aircraft_type, registration, serial_number, notes, active, {_STAMPS})"
        f" SELECT aircraft_type, aircraft_serial, '', '', 1, {_STAMPS} FROM program"
        " WHERE id IN (SELECT min(id) FROM program GROUP BY aircraft_type, aircraft_serial)"
        " ORDER BY id"
    )
    op.execute(
        "INSERT INTO program_aircraft"
        " SELECT p.id, a.id, p.created_at, p.created_by, p.updated_at, p.updated_by"
        " FROM program p JOIN aircraft a"
        " ON a.aircraft_type = p.aircraft_type AND a.registration = p.aircraft_serial"
    )
    # SQLite adds a column with its foreign key only in one statement.
    op.execute("ALTER TABLE flight ADD COLUMN aircraft_id INTEGER REFERENCES aircraft (id)")
    op.execute(
        "UPDATE flight SET aircraft_id = (SELECT aircraft_id FROM program_aircraft"
        " WHERE program_aircraft.program_id = flight.program_id)"
    )
    op.drop_column("program", "aircraft_type")
    op.drop_column("program", "aircraft_serial")
