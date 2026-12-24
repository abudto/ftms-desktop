"""The target conditions of a test point as text, for screens and documents."""

from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.limits import format_speed
from ftms.services.test_points import Point

NOT_SPECIFIED = "Not specified"


def altitude_text(point: Point, units: UnitSystem) -> str | None:
    value = point.content.alt_m
    return None if value is None else format_quantity(value, Quantity.ALTITUDE, units)


def speed_text(point: Point) -> str | None:
    value = point.content.speed
    return None if value is None else format_speed(value, point.content.speed_type)


def condition_rows(point: Point, units: UnitSystem) -> list[tuple[str, str]]:
    content = point.content
    weight = content.weight_kg
    weight_text = None if weight is None else format_quantity(weight, Quantity.WEIGHT, units)
    cg_text = None if content.cg_pct_mac is None else f"{content.cg_pct_mac:g} % MAC"
    return [
        ("Altitude", altitude_text(point, units) or NOT_SPECIFIED),
        ("Speed", speed_text(point) or NOT_SPECIFIED),
        ("Weight", _with_label(weight_text, content.weight_label)),
        ("CG", _with_label(cg_text, content.cg_label)),
        ("Configuration", point.configuration_name or NOT_SPECIFIED),
    ]


def conditions_line(point: Point, units: UnitSystem) -> str:
    """The given conditions on one line."""
    given = [value for _, value in condition_rows(point, units) if value != NOT_SPECIFIED]
    return ", ".join(given) or "No conditions specified"


def _with_label(value: str | None, label: str | None) -> str:
    if value and label:
        return f"{value} ({label})"
    return value or label or NOT_SPECIFIED
