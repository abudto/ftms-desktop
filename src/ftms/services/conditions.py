"""The target conditions of a test point as text, for screens and documents."""

from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.inputs import PointContent
from ftms.services.limits import format_speed
from ftms.services.test_points import Point

NOT_SPECIFIED = "Not specified"
THIS_POINT = "This point"  # says which value of a list a point is for


def altitude_text(point: Point, units: UnitSystem) -> str | None:
    value = point.content.alt_m
    return None if value is None else format_quantity(value, Quantity.ALTITUDE, units)


def speed_text(point: Point) -> str | None:
    value = point.content.speed
    return None if value is None else format_speed(value, point.content.speed_type)


def condition_rows(point: Point, units: UnitSystem) -> list[tuple[str, str]]:
    content = point.content
    rows = app_conditions(point, units)
    if not content.test_conditions:
        return rows
    # The requirement's own words follow the values the app knows.
    rows = [row for row in rows if row[1] != NOT_SPECIFIED]
    if content.condition_ref:
        rows.append(("Condition", content.condition_ref))
    return rows + text_conditions(content.test_conditions)


def proposal_text(point: PointContent, units: UnitSystem) -> str:
    """What sets a proposed point apart from the others of its requirement."""
    parts = [text for name, text in text_conditions(point.test_conditions) if name == THIS_POINT]
    if not parts and point.alt_m is not None:
        parts = [format_quantity(point.alt_m, Quantity.ALTITUDE, units)]
    return ", ".join(parts)


def text_conditions(text: str) -> list[tuple[str, str]]:
    """The conditions of a requirement as pairs. Each line is `heading: value`."""
    pairs = []
    for line in filter(None, map(str.strip, text.splitlines())):
        heading, separator, value = line.partition(": ")
        pairs.append((heading, value) if separator else ("Other", line))
    return pairs


def app_conditions(point: Point, units: UnitSystem) -> list[tuple[str, str]]:
    """The conditions that have a field of their own in the app."""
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
    given = [value for _, value in app_conditions(point, units) if value != NOT_SPECIFIED]
    if point.content.condition_ref:
        given.append(point.content.condition_ref)
    return ", ".join(given) or "No conditions specified"


def _with_label(value: str | None, label: str | None) -> str:
    if value and label:
        return f"{value} ({label})"
    return value or label or NOT_SPECIFIED
