"""Checked input for the services. `build` turns Pydantic errors into readable messages."""

from typing import Annotated, Self

import pydantic
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ftms.domain.errors import ValidationError
from ftms.domain.requirements import Discipline, Priority, SpeedType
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
    aircraft_type: Text = Field(title="Aircraft type")
    aircraft_serial: Text = Field(title="Serial or registration")
    description: str = Field("", title="Description")
    objectives: str = Field("", title="Objectives")
    unit_system: UnitSystem = Field(UnitSystem.SI, title="Units")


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

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        _check_order(self, ("min_weight_kg", "max_weight_kg"), ("nz_min", "nz_max"))
        _check_order(self, ("cg_fwd_pct_mac", "cg_aft_pct_mac"))
        return self


class RequirementInput(InputModel):
    """SRS-FTR-001. A test condition that is not specified is None."""

    title: Text = Field(title="Title")
    discipline: Discipline = Field(title="Discipline")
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

    @model_validator(mode="after")
    def _check_ranges(self) -> Self:
        _check_order(self, ("alt_min_m", "alt_max_m"), ("speed_min", "speed_max"))
        return self


class PointInput(InputModel):
    """A test point (SRS-TP-002). A condition that is not specified is None."""

    requirement_ids: tuple[int, ...] = Field(min_length=1, title="At least one requirement")
    technique_code: Text = Field(title="Test technique")
    title: Text = Field(title="Title")
    alt_m: float | None = Field(None, title="Altitude")
    speed_type: SpeedType = Field(SpeedType.KCAS, title="Speed type")
    speed: float | None = Field(None, ge=0, title="Speed")
    weight_kg: float | None = Field(None, gt=0, title="Weight")
    weight_label: WeightLabel | None = Field(None, title="Weight label")
    cg_pct_mac: float | None = Field(None, title="CG")
    cg_label: CgLabel | None = Field(None, title="CG label")
    configuration_id: int | None = Field(None, title="Configuration")
    data_requirements: str = Field("", title="Data requirements")
    notes: str = Field("", title="Notes")
    runs_required: int = Field(1, ge=1, le=99, title="Good runs required")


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
