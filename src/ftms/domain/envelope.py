"""Where a test point lies in the envelope, for hazard suggestions (SRS-HL-003)."""

from enum import StrEnum

from ftms.domain.atmosphere import mach_to_kcas
from ftms.domain.requirements import SpeedType

LOW_SPEED_FACTOR = 1.3  # times the stall speed
HIGH_SPEED_FACTOR = 0.9  # times Vmo or Mmo
HIGH_ALTITUDE_FACTOR = 0.8  # times the maximum altitude


class Region(StrEnum):
    LOW_SPEED = "Low speed"
    HIGH_SPEED = "High speed"
    HIGH_ALTITUDE = "High altitude"


def regions(
    altitude_m: float | None,
    speed: float | None,
    speed_type: SpeedType,
    *,
    stall_speed_kcas: float | None,
    vmo_kcas: float | None,
    mmo: float | None,
    max_alt_m: float | None,
) -> dict[Region, bool | None]:
    """For each region: inside, outside, or None when that cannot be determined."""
    is_mach = speed_type is SpeedType.MACH
    kcas = speed
    if is_mach and speed is not None:
        kcas = None if altitude_m is None else mach_to_kcas(speed, altitude_m)

    low = None
    if kcas is not None and stall_speed_kcas is not None:
        low = kcas < LOW_SPEED_FACTOR * stall_speed_kcas

    # One answer per limit that is set; None when the speed cannot be compared with it.
    checks: list[bool | None] = []
    if vmo_kcas is not None:
        checks.append(None if kcas is None else kcas > HIGH_SPEED_FACTOR * vmo_kcas)
    if mmo is not None:
        if speed is None:
            checks.append(None)
        elif is_mach:
            checks.append(speed > HIGH_SPEED_FACTOR * mmo)
        else:
            bound = (
                None if altitude_m is None else mach_to_kcas(HIGH_SPEED_FACTOR * mmo, altitude_m)
            )
            checks.append(None if bound is None else speed > bound)
    high = True if True in checks else None if not checks or None in checks else False

    altitude = None
    if altitude_m is not None and max_alt_m is not None:
        altitude = altitude_m > HIGH_ALTITUDE_FACTOR * max_alt_m
    return {Region.LOW_SPEED: low, Region.HIGH_SPEED: high, Region.HIGH_ALTITUDE: altitude}
