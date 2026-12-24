"""Turns a requirement document into requirements with proposed test points (SDD 7.6)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product

from ftms.domain.requirements import Discipline, Priority
from ftms.domain.test_points import CgLabel, WeightLabel
from ftms.domain.units import Quantity, UnitSystem, to_si
from ftms.services.conditions import THIS_POINT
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
_ALTITUDES = re.compile(rf"((?:{_NUMBER})(?:\s*(?:,|&|/|and)\s*(?:{_NUMBER}))*)\s*ft\b(?!\s*AGL)")
_SPEEDS = re.compile(r"\bat (\d+(?:, (?:and )?\d+| and \d+)+) (KIAS|KCAS)\b")
_NAMED_SPEED = re.compile(r"V[A-Z0-9]+(?: ?[+-] ?\d+ kt)?")


def guess_technique(title: str) -> str | None:
    """The technique a requirement title points to. The user can choose another one."""
    found = (code for pattern, code in _TECHNIQUES if re.search(pattern, title, re.IGNORECASE))
    return next(found, None)


def guess_discipline(team: str) -> Discipline | None:
    """The discipline that the team name mentions first."""
    text = team.lower()
    named = [item for item in Discipline if item.value.lower() in text]
    return min(named, key=lambda item: text.index(item.value.lower()), default=None)


def imported_requirement(
    document: SourceDocument,
    source: SourceRequirement,
    short_name: str,
    technique_code: str,
    discipline: Discipline | None,
    priority: Priority | None,
    requester: str,
) -> ImportedRequirement:
    points = propose_points(source, technique_code)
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


def propose_points(source: SourceRequirement, technique_code: str) -> list[PointContent]:
    """One point for every combination of the listed values of each row (SRS-FTR-011)."""
    points = []
    for row in source.conditions:
        [condition_id, *_] = row.values()
        cells = dict(list(row.items())[1:])
        lists = [options for name, text in cells.items() for options in _options(name, text)]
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


def _point_title(cells: dict[str, str]) -> str | None:
    """The second column names the test, unless it already holds a condition value."""
    name, text = next(iter(cells.items()), ("", ""))
    return None if not text or re.search(r"altitude|weight|speed", name, re.IGNORECASE) else text


def _options(heading: str, text: str) -> list[Sequence[_Option]]:
    """The lists of values in one cell. A single value is a list of one."""
    name = heading.lower()
    found: list[Sequence[_Option]] = []
    if "altitude" in name:
        found.append(_altitudes(text))
    if "speed" in name:
        found.append(_speeds(text))
    weight, cg = text, text
    if "cg" in name and "weight" in name:
        weight, _, cg = text.rpartition("/")
    if "weight" in name:
        found.append(_weights(weight))
    if "cg" in name:
        found.append(_cg_positions(cg))
    return [options for options in found if options]


def _altitudes(text: str) -> list[_Option]:
    match = _ALTITUDES.match(text)
    if match is None:
        return []
    return [
        _Option(
            f"{number} ft",
            {
                "alt_m": to_si(
                    float(number.replace(",", "")), Quantity.ALTITUDE, UnitSystem.IMPERIAL
                )
            },
        )
        for number in re.findall(_NUMBER, match[1])
    ]


def _speeds(text: str) -> list[_Option]:
    if match := _SPEEDS.search(text):
        numbers, unit = re.findall(r"\d+", match[1]), match[2]
        # Indicated speed is not calibrated speed, so KIAS stays text.
        return [
            _Option(f"{number} {unit}", {"speed": float(number)} if unit == "KCAS" else {})
            for number in numbers
        ]
    for part in text.split(";"):
        items = re.split(r",\s*(?:and\s+)?|\s+and\s+", part.strip())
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
