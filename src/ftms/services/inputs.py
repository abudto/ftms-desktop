"""Checked input for the services. `build` turns Pydantic errors into readable messages."""

from datetime import date
from typing import Annotated, Self

import pydantic
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ftms.domain.envelope import Region
from ftms.domain.errors import ValidationError
from ftms.domain.people import Affiliation, CrewFunction
from ftms.domain.requirements import Priority, SpeedType
from ftms.domain.risk import Probability, RiskLevel, Severity
from ftms.domain.statuses import PointResult
from ftms.domain.test_points import CgLabel, WeightLabel
from ftms.domain.units import UnitSystem

type Text = Annotated[str, Field(min_length=1)]


class InputModel(BaseModel):
    model_config = ConfigDict(
        frozen=True, str_strip_whitespace=True, allow_inf_nan=False, from_attributes=True
    )


class ProgramInput(InputModel):
    """SRS-PRG-001 and SRS-PRG-005."""

    name: Text = Field(title="Program name")
    aircraft_ids: tuple[int, ...] = Field(min_length=1, title="At least one aircraft")
    description: str = Field("", title="Description")
    objectives: str = Field("", title="Objectives")
    unit_system: UnitSystem = Field(UnitSystem.SI, title="Units")


class AircraftInput(InputModel):
    """An aircraft of the shared list (SRS-AC-001)."""

    aircraft_type: Text = Field(title="Aircraft type")
    registration: Text = Field(title="Registration")
    serial_number: str = Field("", title="Serial number")
    max_weight_kg: float | None = Field(None, gt=0, title="Maximum takeoff weight")
    fuel_capacity_kg: float | None = Field(None, gt=0, title="Fuel capacity")
    notes: str = Field("", title="Notes")


class CrewInput(InputModel):
    """A member of the crew list (SRS-CREW-002)."""

    name: Text = Field(title="Name")
    callsign: str = Field("", title="Callsign")
    function: CrewFunction = Field(title="Function")
    affiliation: Affiliation | None = Field(None, title="Affiliation")
    notes: str = Field("", title="Notes")


class ConfigurationInput(InputModel):
    """SRS-PRG-002."""

    name: Text = Field(title="Configuration name")
    description: str = Field("", title="Description")


class LimitsInput(InputModel):
    """SRS-PRG-003. A limit that is not known yet is None."""

    vmo_kcas: float | None = Field(None, gt=0, title="Vmo")
    mmo: float | None = Field(None, gt=0, title="Mmo")
    max_alt_m: float | None = Field(None, gt=0, title="Maximum altitude")
    min_weight_kg: float | None = Field(None, gt=0, title="Minimum weight")
    max_weight_kg: float | None = Field(None, gt=0, title="Maximum weight")
    cg_fwd_pct_mac: float | None = Field(None, title="Forward CG limit")
    cg_aft_pct_mac: float | None = Field(None, title="Aft CG limit")
    nz_min: float | None = Field(None, title="Minimum load factor")
    nz_max: float | None = Field(None, title="Maximum load factor")
    stall_speed_kcas: float | None = Field(None, gt=0, title="Stall speed")

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        _check_order(self, ("min_weight_kg", "max_weight_kg"), ("nz_min", "nz_max"))
        _check_order(self, ("cg_fwd_pct_mac", "cg_aft_pct_mac"))
        return self


class RequirementInput(InputModel):
    """SRS-FTR-001. A test condition that is not specified is None."""

    title: Text = Field(title="Title")
    discipline: Text = Field(title="Discipline")
    requester: Text = Field(title="Requester")
    objective: Text = Field(title="Objective")
    parameters: Text = Field(title="Parameters to measure")
    alt_min_m: float | None = Field(None, title="Minimum altitude")
    alt_max_m: float | None = Field(None, title="Maximum altitude")
    speed_type: SpeedType = Field(SpeedType.KCAS, title="Speed type")
    speed_min: float | None = Field(None, ge=0, title="Minimum speed")
    speed_max: float | None = Field(None, gt=0, title="Maximum speed")
    weight_kg: float | None = Field(None, gt=0, title="Weight")
    cg_pct_mac: float | None = Field(None, title="CG")
    configuration_id: int | None = Field(None, title="Configuration")
    success_criteria: Text = Field(title="Success criteria")
    priority: Priority = Field(title="Priority")
    cert_reference: str = Field("", title="Certification reference")
    procedure: str = Field("", title="Test procedure")
    prerequisites: str = Field("", title="Prerequisites")

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        _check_order(self, ("alt_min_m", "alt_max_m"), ("speed_min", "speed_max"))
        return self


class PointContent(InputModel):
    """A test point without its links, as proposed by an imported requirement (SRS-FTR-011)."""

    technique_code: str = Field("", title="Test technique")  # a code of the list, or own words
    title: Text = Field(title="Title")
    alt_m: float | None = Field(None, title="Altitude")
    speed_type: SpeedType = Field(SpeedType.KCAS, title="Speed type")
    speed: float | None = Field(None, ge=0, title="Speed")
    weight_kg: float | None = Field(None, gt=0, title="Weight")
    weight_label: WeightLabel | None = Field(None, title="Weight label")
    cg_pct_mac: float | None = Field(None, title="CG")
    cg_label: CgLabel | None = Field(None, title="CG label")
    configuration_id: int | None = Field(None, title="Configuration")
    condition_ref: str = Field("", title="Condition ID")
    test_conditions: str = Field("", title="Conditions from the requirement")
    data_requirements: str = Field("", title="Data requirements")
    notes: str = Field("", title="Notes")
    runs_required: int = Field(1, ge=1, le=99, title="Good runs required")


class PointInput(PointContent):
    """A test point (SRS-TP-002). A condition that is not specified is None."""

    requirement_ids: tuple[int, ...] = Field(min_length=1, title="At least one requirement")


class FthaInput(InputModel):
    """The heading of a hazard analysis (SRS-HA-002)."""

    title: Text = Field(title="Title")
    point_ids: tuple[int, ...] = Field(title="Test points")
    raised_risk: RiskLevel | None = Field(None, title="Raised overall risk")


class HazardInput(InputModel):
    """One hazard of an analysis (SRS-HA-003). Ratings can be missing until it is submitted."""

    description: Text = Field(title="Hazard")
    causes: str = Field("", title="Causes")
    effects: str = Field("", title="Effects")
    mitigations: str = Field("", title="Mitigations")
    minimizing_procedures: str = Field("", title="Minimizing procedures")
    emergency_procedures: str = Field("", title="Emergency procedures")
    severity_before: Severity | None = Field(None, title="Severity before mitigation")
    probability_before: Probability | None = Field(None, title="Probability before mitigation")
    severity_after: Severity | None = Field(None, title="Severity after mitigation")
    probability_after: Probability | None = Field(None, title="Probability after mitigation")


class LibraryHazardInput(InputModel):
    """A reusable hazard with its metadata (SRS-HL-002, SRS-HL-003)."""

    description: Text = Field(title="Hazard")
    causes: Text = Field(title="Typical causes")
    effects: Text = Field(title="Typical effects")
    mitigations: Text = Field(title="Typical mitigations")
    emergency_procedures: Text = Field(title="Typical emergency procedures")
    severity: Severity = Field(title="Default severity")
    probability: Probability = Field(title="Default probability")
    techniques: tuple[Text, ...] = Field(min_length=1, title="At least one technique")
    regions: tuple[Region, ...] = Field((), title="Regions")
    phases: tuple[Text, ...] = Field((), title="Flight phases")
    categories: tuple[Text, ...] = Field((), title="Aircraft categories")
    systems: tuple[Text, ...] = Field((), title="Systems")


class CardInput(InputModel):
    """What the user writes on a test card; the rest comes from its point (SRS-CARD-002)."""

    tolerances: str = Field("", title="Tolerances")
    procedure_steps: Text = Field(title="Procedure steps")
    data_to_record: str = Field("", title="Data to record")
    limits: str = Field("", title="Limits")
    abort_criteria: Text = Field(title="Abort criteria")


class FlightInput(InputModel):
    """A planned flight (SRS-SEQ-001)."""

    flight_number: Text = Field(title="Flight number")
    planned_date: date = Field(title="Planned date")
    aircraft_id: int = Field(title="Aircraft")
    configuration_id: int | None = Field(None, title="Configuration")
    pilot: Text = Field(title="Pilot")
    copilot: str = Field("", title="Co-pilot")
    fte: Text = Field(title="Flight test engineer")


class FlightLogInput(InputModel):
    """What is recorded for a whole flight (SRS-LOG-001)."""

    configuration_id: int | None = Field(None, title="Configuration")
    pilot: Text = Field(title="Pilot")
    copilot: str = Field("", title="Co-pilot")
    fte: Text = Field(title="Flight test engineer")
    takeoff_weight_kg: float | None = Field(None, gt=0, title="Takeoff weight")
    fuel_kg: float | None = Field(None, ge=0, title="Fuel at takeoff")
    takeoff_utc: AwareDatetime | None = Field(None, title="Takeoff time")
    landing_utc: AwareDatetime | None = Field(None, title="Landing time")

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        _check_order(self, ("takeoff_utc", "landing_utc"))
        return self


class PointLogInput(InputModel):
    """What is recorded for one test card (SRS-LOG-002)."""

    result: PointResult = Field(title="Result")
    on_condition_start_utc: AwareDatetime | None = Field(None, title="Start of time on condition")
    on_condition_end_utc: AwareDatetime | None = Field(None, title="End of time on condition")
    pilot_comments: str = Field("", title="Pilot comments")
    fte_comments: str = Field("", title="FTE comments")
    anomalies: str = Field("", title="Anomalies")

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        _check_order(self, ("on_condition_start_utc", "on_condition_end_utc"))
        return self


def _check_order(model: BaseModel, *pairs: tuple[str, str]) -> None:
    fields = type(model).model_fields
    for low_name, high_name in pairs:
        low, high = getattr(model, low_name), getattr(model, high_name)
        if low is not None and high is not None and low > high:
            low_title, high_title = fields[low_name].title, fields[high_name].title
            raise ValueError(f"{low_title} is greater than {str(high_title).lower()}.")


def build[M: InputModel](model: type[M], **values: object) -> M:
    """Create an input, or raise a ValidationError that names every problem."""
    try:
        return model.model_validate(values)
    except pydantic.ValidationError as error:
        problems = []
        for detail in error.errors():
            name = str(detail["loc"][0]) if detail["loc"] else None
            title = model.model_fields[name].title if name else None
            problems.append(_message(title, detail["type"], detail["input"], detail["msg"]))
        raise ValidationError(*problems) from error


def _message(title: str | None, kind: str, value: object, message: str) -> str:
    if title is None:
        return message.removeprefix("Value error, ")
    if kind == "missing" or value is None or value == "":
        return f"{title} is required."
    if kind in ("string_too_short", "too_short"):
        return f"{title} is required."
    if kind in ("float_parsing", "finite_number"):
        return f"{title} must be a number, for example 35000 or 0.78."
    if kind == "greater_than":
        return f"{title} must be greater than 0."
    if kind == "greater_than_equal":
        return f"{title} cannot be negative."
    return f"{title}: {message}."
