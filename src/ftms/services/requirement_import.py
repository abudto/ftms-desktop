"""Turns a requirement document into requirements with proposed test points (SDD 7.6)."""

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import product

from ftms.domain.requirements import Priority
from ftms.domain.test_points import CgLabel, WeightLabel
from ftms.domain.units import Quantity, UnitSystem, to_si
from ftms.services.conditions import (
    ALTITUDE_AND_SPEED,
    THIS_POINT,
    WEIGHT_AND_CG,
    condition_group,
)
from ftms.services.inputs import PointContent, RequirementInput, build
from ftms.services.requirements import ImportedRequirement


@dataclass(frozen=True)
class SourceRequirement:
    """A requirement as written in the document."""

    reference: str
    title: str
    objective: str
    regulation: str
    parameters: str
    procedure: str
    prerequisites: str
    success_criteria: str
    conditions: tuple[dict[str, str], ...]  # one per row; the first column is the condition ID


@dataclass(frozen=True)
class SourceDocument:
    document_id: str
    team: str
    requirements: tuple[SourceRequirement, ...]


class ListKind(StrEnum):
    """The conditions whose listed values can each give a point."""

    ALTITUDE = "Altitude"
    SPEED = "Speed"
    WEIGHT = "Weight"
    CG = "CG"


# A list of one row of the conditions: the index of the row, and the kind
type ListKey = tuple[int, ListKind]


@dataclass(frozen=True)
class _Option:
    """One value of a list in a condition, such as one of two altitudes."""

    text: str
    values: dict[str, object]


# The first match in the title of a requirement decides.
_TECHNIQUES = (
    (r"position error|air data", "CAL"),
    (r"stall", "STALL"),
    (r"zero.thrust|feathered|windmilling", "PROP"),
    (r"dive|diving|high.speed descent", "DIVE"),
    (r"takeoff|accelerate.stop", "TO"),
    (r"climb", "CLIMB"),
    (r"landing", "LDG"),
    (r"level flight|cruise|speed.power|specific range", "LEVEL"),
    (r"acceleration", "ACCEL"),
    (r"system", "SYS"),
)
_NUMBER = r"\d{1,3}(?:,\d{3})+|\d+"
_AND = r"\s*(?:,\s*and\b|,|&|/|\band\b)\s*"
_FEET = r"\s*ft\b(?!\s*AGL)"
_ALTITUDES = re.compile(rf"((?:{_NUMBER})(?:{_AND}(?:{_NUMBER}))*){_FEET}")
# "14,000 ft (VMO) & 26,000 ft (MMO)"
_ALTITUDE = rf"(?:{_NUMBER}){_FEET}(?:\s*\([^)]*\))?"
_ALTITUDES_WITH_NOTES = re.compile(rf"{_ALTITUDE}(?:{_AND}{_ALTITUDE})+")
_LOWEST_UNNAMED_FT = 1000  # under another heading, a smaller number is probably no altitude
_SPEEDS = re.compile(r"\bat (\d+(?:, (?:and )?\d+| and \d+)+) (KIAS|KCAS)\b")
# "VYSE", "0.85 VMO", "1.2 VS1(TO)", "VMO/MMO", "VYSE + 15 kt" and LRC, the long-range cruise speed
_NAMED_SPEED = re.compile(
    r"(?:\d+(?:\.\d+)? ?)?[VM][A-Z0-9]+(?:\([A-Z]+\))?(?: ?/ ?[VM][A-Z0-9]+)?(?: ?[+-] ?\d+ kt)?"
    r"|LRC"
)


def guess_technique(title: str) -> str | None:
    """The technique a requirement title points to. The user can choose another one."""
    found = (code for pattern, code in _TECHNIQUES if re.search(pattern, title, re.IGNORECASE))
    return next(found, None)


def guess_discipline(team: str, known: Iterable[str]) -> str:
    """The known discipline that the team name mentions first, or nothing."""
    text = team.lower()
    named = [item for item in known if item.lower() in text]
    return min(named, key=lambda item: text.index(item.lower()), default="")


def imported_requirement(
    document: SourceDocument,
    source: SourceRequirement,
    short_name: str,
    technique_code: str,
    discipline: str,
    priority: Priority | None,
    requester: str,
    together: Collection[ListKey] = (),
) -> ImportedRequirement:
    points = propose_points(source, technique_code, together)
    altitudes = [point.alt_m for point in points if point.alt_m is not None]
    content = build(
        RequirementInput,
        title=source.title,
        discipline=discipline,
        requester=requester,
        objective=source.objective,
        parameters=source.parameters,
        alt_min_m=min(altitudes, default=None),
        alt_max_m=max(altitudes, default=None),
        success_criteria=source.success_criteria,
        priority=priority,
        cert_reference=source.regulation,
        procedure=source.procedure,
        prerequisites=source.prerequisites,
    )
    return ImportedRequirement(
        document=document.document_id,
        short_name=short_name,
        test_number=number_tests(document)[source.reference],
        reference=source.reference,
        content=content,
        points=tuple(points),
    )


def number_tests(document: SourceDocument) -> dict[str, int]:
    """The number of each test: the one in its ID, such as 5 in FTR-PERF-005.

    When two tests share a number, all of them are counted in the order of the document.
    """
    references = [item.reference for item in document.requirements]
    numbers = [int(re.sub(r"^.*\D", "", reference)) for reference in references]
    if len(set(numbers)) < len(numbers):
        numbers = list(range(1, len(references) + 1))
    return dict(zip(references, numbers, strict=True))


def value_lists(source: SourceRequirement) -> dict[ListKey, tuple[str, ...]]:
    """The conditions with more than one value, which can be split into points."""
    return {
        (row, kind): tuple(option.text for option in options)
        for row, cells in enumerate(source.conditions)
        for kind, options in _row_options(_conditions(cells)).items()
        if len(options) > 1
    }


def propose_points(
    source: SourceRequirement, technique_code: str, together: Collection[ListKey] = ()
) -> list[PointContent]:
    """One point for every combination of the listed values of each row (SRS-FTR-011).

    The lists in `together` are not split: their values stay in the text of one point.
    """
    points = []
    for index, row in enumerate(source.conditions):
        [condition_id, *_] = row.values()
        cells = _conditions(row)
        lists = [
            options
            for kind, options in _row_options(cells).items()
            if len(options) == 1 or (index, kind) not in together
        ]
        for chosen in product(*lists):
            lines = [f"{name}: {text}" for name, text in cells.items() if text]
            # Say which of the listed values this point is for.
            split = [
                option.text
                for option, options in zip(chosen, lists, strict=True)
                if len(options) > 1
            ]
            if split:
                lines.insert(0, f"{THIS_POINT}: {', '.join(split)}")
            values: dict[str, object] = {}
            for option in chosen:
                values |= option.values
            points.append(
                build(
                    PointContent,
                    technique_code=technique_code,
                    title=", ".join([_point_title(cells) or source.title, *split]),
                    condition_ref=f"{source.reference} / {condition_id}",
                    test_conditions="\n".join(lines),
                    data_requirements=source.parameters,
                    **values,
                )
            )
    return points


def _conditions(row: dict[str, str]) -> dict[str, str]:
    """The cells of a row without the first one, which is the condition ID."""
    return dict(list(row.items())[1:])


def _point_title(cells: dict[str, str]) -> str | None:
    """The second column names the test, unless it already holds a condition value."""
    name, text = next(iter(cells.items()), ("", ""))
    is_value = condition_group(name) in (WEIGHT_AND_CG, ALTITUDE_AND_SPEED)
    return None if not text or is_value else text


def _row_options(cells: dict[str, str]) -> dict[ListKind, Sequence[_Option]]:
    """The values of each kind in a row, in the order of the cells.

    When several cells give values of one kind, the first list with more than one is used.
    """
    found: dict[ListKind, Sequence[_Option]] = {}
    for name, text in cells.items():
        for kind, options in _cell_options(name.lower(), text):
            if options and (kind not in found or len(found[kind]) == 1 < len(options)):
                found[kind] = options
    return found


def _cell_options(name: str, text: str) -> list[tuple[ListKind, Sequence[_Option]]]:
    found: list[tuple[ListKind, Sequence[_Option]]] = [
        (ListKind.ALTITUDE, _altitudes(text, named="altitude" in name))
    ]
    if "speed" in name:
        found.append((ListKind.SPEED, _speeds(text)))
    weight, cg = text, text
    if "cg" in name and "weight" in name:
        weight, _, cg = text.rpartition("/")
    if "weight" in name:
        found.append((ListKind.WEIGHT, _weights(weight)))
    if "cg" in name:
        found.append((ListKind.CG, _cg_positions(cg)))
    return found


def _altitudes(text: str, named: bool) -> list[_Option]:
    """The altitudes at the start of a part of the cell. `named`: its heading says altitude."""
    for part in map(str.strip, text.split(";")):
        if match := _ALTITUDES_WITH_NOTES.match(part):
            texts = re.findall(_ALTITUDE, match[0])
        elif match := _ALTITUDES.match(part):
            texts = [f"{number} ft" for number in re.findall(_NUMBER, match[1])]
        else:
            continue
        feet = [float(re.findall(_NUMBER, item)[0].replace(",", "")) for item in texts]
        if named or min(feet) >= _LOWEST_UNNAMED_FT:
            return [
                _Option(item, {"alt_m": to_si(value, Quantity.ALTITUDE, UnitSystem.IMPERIAL)})
                for item, value in zip(texts, feet, strict=True)
            ]
    return []


def _speeds(text: str) -> list[_Option]:
    if match := _SPEEDS.search(text):
        numbers, unit = re.findall(r"\d+", match[1]), match[2]
        # Indicated speed is not calibrated speed, so KIAS stays text.
        return [
            _Option(f"{number} {unit}", {"speed": float(number)} if unit == "KCAS" else {})
            for number in numbers
        ]
    for part in text.split(";"):
        # Without "Trim at" before the list, and a remark such as "(15° bank release)" after it
        speeds = re.sub(r"^(?:trim )?at |\s+\([^)]*\)$", "", part.strip(), flags=re.IGNORECASE)
        items = re.split(r",\s*(?:and\s+)?|\s*&\s*|\s+and\s+", speeds)
        if len(items) > 1 and all(_NAMED_SPEED.fullmatch(item) for item in items):
            return [_Option(item, {}) for item in items]
    return []


def _weights(text: str) -> list[_Option]:
    options = []
    for item in re.split(r"\s*&\s*", text.strip()):
        if "W/δ" in text and "W/δ" not in item:
            item += " W/δ"  # "Low & High W/δ"
        label = None
        if re.search(r"(?<!% )\bMTOW\b|\bheavy\b", item, re.IGNORECASE):
            label = WeightLabel.HEAVY
        elif re.search(r"\blight\b|\bmin\b", item, re.IGNORECASE):
            label = WeightLabel.LIGHT
        elif re.search(r"\bmid (?:wt|weight)\b", item, re.IGNORECASE):
            label = WeightLabel.MID
        options.append(_Option(item, {"weight_label": label}))
    return options if text.strip() else []


def _cg_positions(text: str) -> list[_Option]:
    words = re.findall(r"\b(fwd|forward|mid|aft)\b", text, re.IGNORECASE)
    labels = {"fwd": CgLabel.FORWARD, "forward": CgLabel.FORWARD, "mid": CgLabel.MID}
    found = [labels.get(word.lower(), CgLabel.AFT) for word in words]
    return [_Option(f"{label} CG", {"cg_label": label}) for label in dict.fromkeys(found)]
