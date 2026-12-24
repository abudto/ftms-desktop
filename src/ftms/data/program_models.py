"""Tables of the program database, ftms.db (SDD section 8.1)."""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Dialect,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UtcDateTime(TypeDecorator[datetime]):
    """Stores times in UTC and gives them back marked as UTC (SRS-DATA-003)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Times must have a time zone.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        }
    )
    type_annotation_map = {datetime: UtcDateTime}


class Stamped:
    """Who created and changed a record, and when (SRS-DATA-001)."""

    created_at: Mapped[datetime]
    created_by: Mapped[str]
    updated_at: Mapped[datetime]
    updated_by: Mapped[str]


class ProgramRow(Stamped, Base):
    __tablename__ = "program"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str]
    objectives: Mapped[str]
    unit_system: Mapped[str]
    archived: Mapped[bool]

    aircraft_links: Mapped[list["ProgramAircraftRow"]] = relationship(
        cascade="all, delete-orphan", order_by="ProgramAircraftRow.aircraft_id"
    )

    @property
    def aircraft_ids(self) -> tuple[int, ...]:
        return tuple(link.aircraft_id for link in self.aircraft_links)


class AircraftRow(Stamped, Base):
    """The aircraft list, shared by all programs (SRS-AC-001)."""

    __tablename__ = "aircraft"
    __table_args__ = (UniqueConstraint("aircraft_type", "registration"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    aircraft_type: Mapped[str]
    registration: Mapped[str]
    serial_number: Mapped[str]
    max_weight_kg: Mapped[float | None]
    fuel_capacity_kg: Mapped[float | None]
    notes: Mapped[str]
    active: Mapped[bool]


class ProgramAircraftRow(Stamped, Base):
    __tablename__ = "program_aircraft"

    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"), primary_key=True)
    aircraft_id: Mapped[int] = mapped_column(ForeignKey("aircraft.id"), primary_key=True)

    aircraft: Mapped[AircraftRow] = relationship()


class ConfigurationRow(Stamped, Base):
    __tablename__ = "configuration"
    __table_args__ = (UniqueConstraint("program_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    name: Mapped[str]
    description: Mapped[str]


class ProgramLimitsRow(Stamped, Base):
    __tablename__ = "program_limits"

    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"), primary_key=True)
    vmo_kcas: Mapped[float | None]
    mmo: Mapped[float | None]
    max_alt_m: Mapped[float | None]
    min_weight_kg: Mapped[float | None]
    max_weight_kg: Mapped[float | None]
    cg_fwd_pct_mac: Mapped[float | None]
    cg_aft_pct_mac: Mapped[float | None]
    nz_min: Mapped[float | None]
    nz_max: Mapped[float | None]
    stall_speed_kcas: Mapped[float | None]


class RiskMatrixCellRow(Stamped, Base):
    __tablename__ = "risk_matrix_cell"

    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"), primary_key=True)
    severity: Mapped[int] = mapped_column(primary_key=True)
    probability: Mapped[str] = mapped_column(primary_key=True)
    risk_level: Mapped[int]


class RequirementRow(Stamped, Base):
    __tablename__ = "flight_test_requirement"
    __table_args__ = (UniqueConstraint("program_id", "ftr_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    ftr_number: Mapped[int]
    title: Mapped[str]
    discipline: Mapped[str]
    requester: Mapped[str]
    objective: Mapped[str]
    parameters: Mapped[str]
    alt_min_m: Mapped[float | None]
    alt_max_m: Mapped[float | None]
    speed_min: Mapped[float | None]
    speed_max: Mapped[float | None]
    speed_type: Mapped[str]
    weight_kg: Mapped[float | None]
    cg_pct_mac: Mapped[float | None]
    configuration_id: Mapped[int | None] = mapped_column(ForeignKey("configuration.id"))
    success_criteria: Mapped[str]
    priority: Mapped[str]
    cert_reference: Mapped[str]
    procedure: Mapped[str]
    prerequisites: Mapped[str]
    # Where an imported requirement comes from. Empty when it was typed in.
    source_document: Mapped[str]
    source_ref: Mapped[str]
    # The ID of the document in the app, and the number of this test in it (SRS-FTR-002).
    short_name: Mapped[str]
    test_number: Mapped[int | None]
    # The test points to create when the requirement is accepted (SRS-FTR-012).
    proposed_points: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True))
    status: Mapped[str]
    return_reason: Mapped[str | None]

    configuration: Mapped[ConfigurationRow | None] = relationship()


class PointRow(Stamped, Base):
    __tablename__ = "test_point"
    # Without autoincrement, SQLite could give a deleted point's ID, and history, to a new one.
    __table_args__ = (
        UniqueConstraint(
            "program_id",
            "number_prefix",
            "tp_number",
            # The name from when the prefix was always a technique code.
            name="uq_test_point_program_id_technique_code_tp_number",
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    # The ID is `<number_prefix>-<tp_number>` (SRS-TP-002).
    number_prefix: Mapped[str]
    tp_number: Mapped[int]
    technique_code: Mapped[str]
    title: Mapped[str]
    alt_m: Mapped[float | None]
    speed: Mapped[float | None]
    speed_type: Mapped[str]
    weight_kg: Mapped[float | None]
    weight_label: Mapped[str | None]
    cg_pct_mac: Mapped[float | None]
    cg_label: Mapped[str | None]
    configuration_id: Mapped[int | None] = mapped_column(ForeignKey("configuration.id"))
    condition_ref: Mapped[str]
    test_conditions: Mapped[str]
    data_requirements: Mapped[str]
    notes: Mapped[str]
    runs_required: Mapped[int]
    status: Mapped[str]

    configuration: Mapped[ConfigurationRow | None] = relationship()
    links: Mapped[list["PointRequirementRow"]] = relationship(cascade="all, delete-orphan")
    requirements: Mapped[list[RequirementRow]] = relationship(
        secondary="test_point_requirement", viewonly=True
    )


class PointRequirementRow(Stamped, Base):
    """Links a test point to a requirement it serves (SRS-TP-003)."""

    __tablename__ = "test_point_requirement"

    test_point_id: Mapped[int] = mapped_column(ForeignKey("test_point.id"), primary_key=True)
    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("flight_test_requirement.id"), primary_key=True
    )


class CounterRow(Stamped, Base):
    """The last number used per ID prefix, so a test point ID is never reused."""

    __tablename__ = "test_point_counter"

    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"), primary_key=True)
    number_prefix: Mapped[str] = mapped_column(primary_key=True)
    last_number: Mapped[int]


class FthaRow(Stamped, Base):
    """One revision of a hazard analysis. Rows are never deleted (SRS-DATA-005)."""

    __tablename__ = "ftha"
    __table_args__ = (UniqueConstraint("program_id", "tha_number", "revision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    tha_number: Mapped[int]
    revision: Mapped[int]
    is_current: Mapped[bool]
    title: Mapped[str]
    technique_code: Mapped[str]
    raised_risk: Mapped[int | None]
    status: Mapped[str]
    author: Mapped[str]
    approver: Mapped[str | None]
    approved_at: Mapped[datetime | None]
    rejection_reason: Mapped[str | None]

    links: Mapped[list["FthaPointRow"]] = relationship(cascade="all, delete-orphan")
    hazards: Mapped[list["FthaHazardRow"]] = relationship(
        cascade="all, delete-orphan", order_by="FthaHazardRow.id"
    )
    contributors: Mapped[list["FthaContributorRow"]] = relationship()


class FthaContributorRow(Stamped, Base):
    """Someone who created, edited or submitted a revision, so cannot approve it."""

    __tablename__ = "ftha_contributor"

    ftha_id: Mapped[int] = mapped_column(ForeignKey("ftha.id"), primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)


class FthaPointRow(Stamped, Base):
    """A covered test point, with a copy of its conditions as they were submitted."""

    __tablename__ = "ftha_test_point"

    ftha_id: Mapped[int] = mapped_column(ForeignKey("ftha.id"), primary_key=True)
    test_point_id: Mapped[int] = mapped_column(ForeignKey("test_point.id"), primary_key=True)
    snapshot_json: Mapped[str | None]

    point: Mapped[PointRow] = relationship()


class FthaHazardRow(Stamped, Base):
    __tablename__ = "ftha_hazard"

    id: Mapped[int] = mapped_column(primary_key=True)
    ftha_id: Mapped[int] = mapped_column(ForeignKey("ftha.id"))
    description: Mapped[str]
    causes: Mapped[str]
    effects: Mapped[str]
    mitigations: Mapped[str]
    minimizing_procedures: Mapped[str]
    emergency_procedures: Mapped[str]
    severity_before: Mapped[int | None]
    probability_before: Mapped[str | None]
    risk_before: Mapped[int | None]
    severity_after: Mapped[int | None]
    probability_after: Mapped[str | None]
    risk_after: Mapped[int | None]
    library_hazard_id: Mapped[int | None]  # in the other database, so no foreign key
    library_version: Mapped[int | None]


class CardRow(Stamped, Base):
    __tablename__ = "test_card"
    __table_args__ = (UniqueConstraint("program_id", "card_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    card_number: Mapped[int]
    test_point_id: Mapped[int] = mapped_column(ForeignKey("test_point.id"), unique=True)
    tolerances: Mapped[str]
    procedure_steps: Mapped[str]
    data_to_record: Mapped[str]
    limits: Mapped[str]
    abort_criteria: Mapped[str]

    point: Mapped[PointRow] = relationship()


class PrerequisiteRow(Stamped, Base):
    """A point that must be Cleared before another one is flown (SRS-SEQ-004)."""

    __tablename__ = "test_point_prerequisite"

    test_point_id: Mapped[int] = mapped_column(ForeignKey("test_point.id"), primary_key=True)
    requires_test_point_id: Mapped[int] = mapped_column(
        ForeignKey("test_point.id"), primary_key=True
    )


class FlightRow(Stamped, Base):
    """A planned flight with its test sequence, and later its log."""

    __tablename__ = "flight"
    __table_args__ = (UniqueConstraint("program_id", "flight_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("program.id"))
    flight_number: Mapped[str]
    planned_date: Mapped[date]
    # Every flight has one. SQLite cannot add a required column to an existing table.
    aircraft_id: Mapped[int | None] = mapped_column(ForeignKey("aircraft.id"))
    configuration_id: Mapped[int | None] = mapped_column(ForeignKey("configuration.id"))
    pilot: Mapped[str]
    copilot: Mapped[str]
    fte: Mapped[str]
    status: Mapped[str]
    buildup_ack: Mapped[str | None]  # the order and risks that were acknowledged
    buildup_ack_by: Mapped[str | None]
    takeoff_weight_kg: Mapped[float | None]
    fuel_kg: Mapped[float | None]
    takeoff_utc: Mapped[datetime | None]
    landing_utc: Mapped[datetime | None]
    debrief_summary: Mapped[str]

    aircraft: Mapped[AircraftRow] = relationship()
    configuration: Mapped[ConfigurationRow | None] = relationship()
    cards: Mapped[list["FlightCardRow"]] = relationship(
        cascade="all, delete-orphan", order_by="FlightCardRow.sequence_order"
    )
    entries: Mapped[list["LogEntryRow"]] = relationship(order_by="LogEntryRow.id")


class FlightCardRow(Stamped, Base):
    """A card in a flight's sequence, with its result once the flight is logged."""

    __tablename__ = "flight_test_card"

    flight_id: Mapped[int] = mapped_column(ForeignKey("flight.id"), primary_key=True)
    test_card_id: Mapped[int] = mapped_column(ForeignKey("test_card.id"), primary_key=True)
    sequence_order: Mapped[int]

    card: Mapped[CardRow] = relationship()
    log: Mapped["PointLogRow | None"] = relationship(viewonly=True)


class PointLogRow(Stamped, Base):
    __tablename__ = "test_point_log"
    __table_args__ = (
        ForeignKeyConstraint(
            ["flight_id", "test_card_id"],
            ["flight_test_card.flight_id", "flight_test_card.test_card_id"],
            name="fk_test_point_log_flight_test_card",
        ),
        UniqueConstraint("flight_id", "test_card_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int]
    test_card_id: Mapped[int]
    result: Mapped[str]
    on_condition_start_utc: Mapped[datetime | None]
    on_condition_end_utc: Mapped[datetime | None]
    pilot_comments: Mapped[str]
    fte_comments: Mapped[str]
    anomalies: Mapped[str]
    snapshot_json: Mapped[str]  # the card as it was flown


class LogEntryRow(Stamped, Base):
    __tablename__ = "flight_log_entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flight.id"))
    timestamp_utc: Mapped[datetime]
    text: Mapped[str]


class AuditRow(Base):
    """One status change. Rows are only ever added (SRS-DATA-002, SRS-DATA-005)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    table_name: Mapped[str]
    record_id: Mapped[int]
    field: Mapped[str]
    old_value: Mapped[str | None]
    new_value: Mapped[str]
    user_name: Mapped[str]
    user_role: Mapped[str]
    timestamp_utc: Mapped[datetime]
    comment: Mapped[str | None]
