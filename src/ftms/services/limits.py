"""Checks test conditions against the program limits (SRS-FTR-008, SRS-TP-008)."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from ftms.data.program_models import ProgramLimitsRow
from ftms.domain.atmosphere import mach_to_kcas
from ftms.domain.requirements import SpeedType
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.inputs import LimitsInput


@dataclass(frozen=True)
class Conditions:
    """The most demanding value of each condition. None means not specified."""

    altitude_m: float | None
    speed: float | None
    speed_type: SpeedType
    weight_kg: float | None
    cg_pct_mac: float | None


def read_limits(session: Session, program_id: int) -> LimitsInput:
    return LimitsInput.model_validate(session.get_one(ProgramLimitsRow, program_id))


def limit_warnings(
    conditions: Conditions, limits: LimitsInput, units: UnitSystem, *, one_point: bool
) -> list[str]:
    """One message per condition outside the limits.

    With `one_point`, altitude and speed belong together, so the speed is also checked
    against the other speed limit: Mmo for a KCAS speed, Vmo for a Mach number.
    """

    def altitude(value: float) -> str:
        return format_quantity(value, Quantity.ALTITUDE, units)

    def weight(value: float) -> str:
        return format_quantity(value, Quantity.WEIGHT, units)

    def cg(value: float) -> str:
        return f"{value:g} % MAC"

    def speed(value: float) -> str:
        return format_speed(value, conditions.speed_type)

    warnings = []

    def check(
        what: str,
        value: float | None,
        side: Literal["above", "below"],
        limit: float | None,
        limit_name: str,
        show: Callable[[float], str],
    ) -> None:
        if _outside(value, side, limit):
            assert value is not None and limit is not None
            warnings.append(f"{what} {show(value)} is {side} {limit_name} ({show(limit)}).")

    is_mach = conditions.speed_type is SpeedType.MACH
    speed_limit, speed_limit_name = (limits.mmo, "Mmo") if is_mach else (limits.vmo_kcas, "Vmo")
    max_weight, min_weight = limits.max_weight_kg, limits.min_weight_kg
    check("Altitude", conditions.altitude_m, "above", limits.max_alt_m, "the maximum", altitude)
    check("Speed", conditions.speed, "above", speed_limit, speed_limit_name, speed)
    if one_point and conditions.altitude_m is not None and conditions.speed is not None:
        other = _other_speed_limit(conditions.speed, is_mach, conditions.altitude_m, limits)
        if other is not None:
            warnings.append(
                f"Speed {speed(conditions.speed)} at {altitude(conditions.altitude_m)} is {other}."
            )
    check("Weight", conditions.weight_kg, "above", max_weight, "the maximum", weight)
    check("Weight", conditions.weight_kg, "below", min_weight, "the minimum", weight)
    check("CG", conditions.cg_pct_mac, "below", limits.cg_fwd_pct_mac, "the forward limit", cg)
    check("CG", conditions.cg_pct_mac, "above", limits.cg_aft_pct_mac, "the aft limit", cg)
    return warnings


def format_speed(value: float, speed_type: SpeedType) -> str:
    return f"Mach {value:g}" if speed_type is SpeedType.MACH else f"{value:g} KCAS"


def _outside(value: float | None, side: Literal["above", "below"], limit: float | None) -> bool:
    # isclose: converting from ft or lb must not make a value at the limit look outside it.
    if value is None or limit is None or math.isclose(value, limit, rel_tol=1e-9):
        return False
    return value > limit if side == "above" else value < limit


def _other_speed_limit(
    speed: float, is_mach: bool, altitude_m: float, limits: LimitsInput
) -> str | None:
    if is_mach:
        kcas = mach_to_kcas(speed, altitude_m)
        if kcas is not None and _outside(kcas, "above", limits.vmo_kcas):
            return f"{kcas:.0f} KCAS, above Vmo ({limits.vmo_kcas:g} KCAS)"
    elif limits.mmo is not None:
        limit = mach_to_kcas(limits.mmo, altitude_m)
        if _outside(speed, "above", limit):
            return f"above Mmo (Mach {limits.mmo:g}, which is {limit:.0f} KCAS there)"
    return None
