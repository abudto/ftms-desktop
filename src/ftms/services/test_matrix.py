"""The test matrix: test points with their conditions side by side (SRS-TP-012)."""

from collections.abc import Sequence
from dataclasses import dataclass

from ftms.domain.units import UnitSystem
from ftms.services.conditions import (
    GROUPS,
    NOT_SPECIFIED,
    OTHER,
    app_conditions,
    condition_group,
    text_conditions,
)
from ftms.services.test_points import Point

_Conditions = Sequence[tuple[str, str]]  # heading and text


@dataclass(frozen=True)
class Matrix:
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]  # in the order of the points


def build_matrix(points: Sequence[Point], units: UnitSystem, one_requirement: bool) -> Matrix:
    """One row per point.

    For one requirement, each condition of its document has its own column. Requirements
    have different headings, so together they share the columns of SDD 7.7.
    """
    known = [
        {name: value for name, value in app_conditions(point, units) if value != NOT_SPECIFIED}
        for point in points
    ]
    names = list(dict.fromkeys(name for values in known for name in values))
    order = ["Altitude", "Speed", "Weight", "CG", "Configuration"]
    names.sort(key=order.index)

    cells_of = _own_cells if one_requirement else _shared_cells
    written = [cells_of(text_conditions(point.content.test_conditions)) for point in points]
    headings = list(dict.fromkeys(name for cells in written for name in cells))
    if not one_requirement:
        headings.sort(key=GROUPS.index)

    rows = [
        (
            point.number,
            ", ".join(point.requirement_numbers),
            point.content.condition_ref,
            point.content.title,
            *(values.get(name, "") for name in names),
            *(cells.get(name, "") for name in headings),
            point.status.value,
        )
        for point, values, cells in zip(points, known, written, strict=True)
    ]
    # The document can use the same heading as the app, for example "Configuration".
    headings = [f"{name} (requirement)" if name in names else name for name in headings]
    first = ("Test point", "Requirements", "Condition", "Title")
    return Matrix((*first, *names, *headings, "Status"), tuple(rows))


def _own_cells(conditions: _Conditions) -> dict[str, str]:
    cells: dict[str, list[str]] = {}
    for heading, text in conditions:
        cells.setdefault(heading, []).append(text)
    return {heading: "; ".join(texts) for heading, texts in cells.items()}


def _shared_cells(conditions: _Conditions) -> dict[str, str]:
    """The text of each shared column, with the headings where they are needed to read it."""
    groups: dict[str, list[tuple[str, str]]] = {}
    for heading, text in conditions:
        groups.setdefault(condition_group(heading), []).append((heading, text))
    cells = {}
    for column, pairs in groups.items():
        named = column == OTHER or len({heading for heading, _ in pairs}) > 1
        cells[column] = "; ".join(
            f"{heading}: {text}" if named and heading != OTHER else text for heading, text in pairs
        )
    return cells
