"""Unit conversion. Values are stored in SI and converted for display (SRS-DATA-004).

Speeds are KCAS or Mach in both unit systems, so they are not converted.
"""

from enum import Enum, StrEnum


class UnitSystem(StrEnum):
    SI = "SI"
    IMPERIAL = "Imperial"


class Quantity(Enum):
    ALTITUDE = "altitude"
    WEIGHT = "weight"


# Display unit, and how many SI units (m or kg) it holds. Both factors are exact by definition.
_UNITS = {
    (UnitSystem.SI, Quantity.ALTITUDE): ("m", 1.0),
    (UnitSystem.SI, Quantity.WEIGHT): ("kg", 1.0),
    (UnitSystem.IMPERIAL, Quantity.ALTITUDE): ("ft", 0.3048),
    (UnitSystem.IMPERIAL, Quantity.WEIGHT): ("lb", 0.45359237),
}


def unit_label(quantity: Quantity, system: UnitSystem) -> str:
    return _UNITS[system, quantity][0]


def from_si(value: float, quantity: Quantity, system: UnitSystem) -> float:
    return value / _UNITS[system, quantity][1]


def to_si(value: float, quantity: Quantity, system: UnitSystem) -> float:
    return value * _UNITS[system, quantity][1]


def format_quantity(value: float, quantity: Quantity, system: UnitSystem) -> str:
    """An SI value as display text, for example 10668 m as "35,000 ft"."""
    return f"{from_si(value, quantity, system):,.0f} {unit_label(quantity, system)}"
