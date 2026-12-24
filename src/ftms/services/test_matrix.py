"""The test matrix: test points with their conditions side by side (SRS-TP-012)."""

from collections.abc import Sequence
from dataclasses import dataclass

from ftms.domain.units import UnitSystem
from ftms.services.conditions import NOT_SPECIFIED, app_conditions, text_conditions
from ftms.services.test_points import Point

JOINED_CONDITIONS = "Conditions from the requirement"


@dataclass(frozen=True)
class Matrix:
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]  # in the order of the points


def build_matrix(points: Sequence[Point], units: UnitSystem, one_requirement: bool) -> Matrix:
    """One row per point.

    For one requirement, each condition of its document has its own column. Requirements
    have different columns, so together their conditions share a single one.
    """
    known = [
        {name: value for name, value in app_conditions(point, units) if value != NOT_SPECIFIED}
        for point in points
    ]
    written = [dict(text_conditions(point.content.test_conditions)) for point in points]
    names = list(dict.fromkeys(name for values in known for name in values))
    order = ["Altitude", "Speed", "Weight", "CG", "Configuration"]
    names.sort(key=order.index)
    headings = list(dict.fromkeys(name for values in written for name in values))
    if not one_requirement:
        headings = [JOINED_CONDITIONS] if headings else []

    rows = []
    for point, values, text in zip(points, known, written, strict=True):
        if one_requirement:
            cells = [text.get(name, "") for name in headings]
        else:
            joined = "; ".join(f"{name}: {value}" for name, value in text.items())
            cells = [joined] if headings else []
        rows.append(
            (
                point.number,
                ", ".join(point.requirement_numbers),
                point.content.condition_ref,
                point.content.title,
                *(values.get(name, "") for name in names),
                *cells,
                point.status.value,
            )
        )
    # The document can use the same heading as the app, for example "Configuration".
    headings = [f"{name} (requirement)" if name in names else name for name in headings]
    first = ("Test point", "Requirements", "Condition", "Title")
    return Matrix((*first, *names, *headings, "Status"), tuple(rows))
