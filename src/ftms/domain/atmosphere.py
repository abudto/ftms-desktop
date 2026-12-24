"""Speed conversion with the ISA standard atmosphere, for subsonic speeds up to 20 km."""

import math

from ftms.domain.requirements import SpeedType

_SEA_LEVEL_SOUND_KT = 661.4786
_TROPOPAUSE_M = 11_000.0
_MODEL_TOP_M = 20_000.0
_TROPOPAUSE_RATIO = (216.65 / 288.15) ** 5.255876  # pressure at 11 km over sea level pressure
_STRATOSPHERE_SCALE_M = 6341.62


def pressure_ratio(altitude_m: float) -> float:
    """Static pressure over sea level pressure at a pressure altitude."""
    if altitude_m <= _TROPOPAUSE_M:
        return float((1 - 0.0065 * altitude_m / 288.15) ** 5.255876)
    return _TROPOPAUSE_RATIO * math.exp(-(altitude_m - _TROPOPAUSE_M) / _STRATOSPHERE_SCALE_M)


def mach_to_kcas(mach: float, altitude_m: float) -> float | None:
    """Calibrated airspeed in knots, or None outside the range of the model."""
    if mach > 1 or altitude_m > _MODEL_TOP_M:
        return None
    impact = pressure_ratio(altitude_m) * ((1 + 0.2 * mach**2) ** 3.5 - 1)
    kcas = _SEA_LEVEL_SOUND_KT * math.sqrt(5 * ((impact + 1) ** (2 / 7) - 1))
    return kcas if kcas <= _SEA_LEVEL_SOUND_KT else None


def as_kcas(speed: float, speed_type: SpeedType, altitude_m: float) -> float | None:
    return speed if speed_type is SpeedType.KCAS else mach_to_kcas(speed, altitude_m)


def speed_limit_kcas(vmo_kcas: float | None, mmo: float | None, altitude_m: float) -> float | None:
    """The lower of Vmo and Mmo at this altitude, or None when neither is known."""
    mmo_kcas = None if mmo is None else mach_to_kcas(mmo, altitude_m)
    known = [limit for limit in (vmo_kcas, mmo_kcas) if limit is not None]
    return min(known, default=None)
