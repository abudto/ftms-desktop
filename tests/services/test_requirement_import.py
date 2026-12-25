from dataclasses import replace

import pytest

from ftms.documents.csv_export import write_table_csv
from ftms.documents.requirement_reader import read_requirements
from ftms.domain.errors import ValidationError
from ftms.domain.requirements import Priority
from ftms.domain.statuses import RequirementStatus
from ftms.domain.units import UnitSystem
from ftms.services.conditions import condition_group
from ftms.services.inputs import RequirementInput
from ftms.services.numbers import short_name
from ftms.services.requirement_import import (
    ListKind,
    guess_discipline,
    guess_technique,
    imported_requirement,
    number_tests,
    propose_points,
    value_lists,
)
from ftms.services.requirements import group_by_document
from ftms.services.test_matrix import build_matrix


@pytest.fixture
def document(requirement_pdf):
    return read_requirements(requirement_pdf())


@pytest.fixture
def items(document):
    return [
        imported_requirement(
            document,
            source,
            "FTR-DEMO",
            code,
            "Performance",
            Priority.HIGH,
            "Flight Performance",
        )
        for source, code in zip(document.requirements, ("STALL", "CLIMB"), strict=True)
    ]


def proposals(document, **cells):
    source = replace(document.requirements[0], conditions=({"Condition ID": "X-01", **cells},))
    return propose_points(source, "LEVEL")


def feet(points):
    return [None if point.alt_m is None else round(point.alt_m / 0.3048) for point in points]


def test_SRS_FTR_011_each_listed_value_gives_a_point(document):
    stall, climb = (propose_points(item, "CLIMB") for item in document.requirements)
    assert [(p.weight_label, p.cg_label) for p in stall] == [
        ("Heavy", "Fwd"),
        ("Light", "Fwd"),
        (None, "Aft"),  # the maximum landing weight is not one of the labels
    ]
    assert feet(climb) == [5000, 15000, None, None, 8000, 8000]
    first = climb[0]
    assert (first.title, first.condition_ref) == (
        "Saw-tooth climb, 5,000 ft",
        "FTR-DEMO-002 / CLB-01",
    )
    assert first.test_conditions.splitlines() == [
        "This point: 5,000 ft",
        "Flight Segment: Saw-tooth climb",
        "Power: MCL",
        "Altitude & Speed: 5,000 / 15,000 ft; 5 speeds from VX",
    ]
    assert climb[5].test_conditions.startswith("This point: VYSE + 10 kt\n")


def test_SRS_FTR_011_a_value_that_is_not_stated_stays_text(document):
    [low, _] = propose_points(document.requirements[1], "CLIMB")[2:4]
    assert (low.alt_m, low.speed) == (None, None)  # height above ground, and indicated speed
    assert "at 120, 140 KIAS" in low.test_conditions
    calibrated = proposals(document, **{"Target Speed": "at 120 and 140 KCAS"})
    assert [point.speed for point in calibrated] == [120, 140]
    [sweep] = proposals(document, **{"Altitude & Speed": "8,000 ft; V2 - 5 kt to V2 + 15 kt"})
    assert sweep.speed is None


def test_SRS_FTR_011_every_combination_of_lists(document):
    cells = {"Weight / CG": "MTOW & 85% MTOW / Fwd & Aft CG", "Altitude": "10,000 & 20,000 ft"}
    points = proposals(document, **cells)
    assert len(points) == 8
    assert points[-1].test_conditions.startswith("This point: ")
    assert {point.weight_label for point in points} == {"Heavy", None}


@pytest.mark.parametrize(
    ("title", "code"),
    [
        ("Airspeed Position Error Calibration", "CAL"),
        ("Zero-Thrust Calibration and Propeller Drag", "PROP"),
        ("High-Speed Descent and Dive", "DIVE"),
        ("Approach Speed and Landing Distance", "LDG"),
        ("Something else", None),
    ],
)
def test_technique_is_suggested_from_the_title(title, code, library):
    assert guess_technique(title) == code
    assert code is None or code in {item.code for item in library.techniques()}


def test_discipline_is_suggested_from_the_team():
    known = ["Aerodynamics", "Flight characteristics", "Performance"]
    assert guess_discipline("Flight Performance & Aerodynamics", known) == "Performance"
    assert guess_discipline("Flight Characteristics & Control", known) == "Flight characteristics"
    assert guess_discipline("Team 5", known) == ""


@pytest.mark.parametrize(
    ("heading", "text", "found"),
    [
        ("Power & Entry", "MCT; 14,000 ft (VMO) & 26,000 ft (MMO)", [14000, 26000]),
        ("Speed Sweep", "10,000 & 25,000 ft; up to VMO", [10000, 25000]),
        ("Ambient", "8,000 ft; verify control", [8000]),
        ("Ambient", "8,000–10,000 ft; slow", [None]),  # a range is not a list
        ("Braking", "50 ft; idle", [None]),  # no altitude heading, and too low to be one
        ("Altitude", "500 & 900 ft", [500, 900]),
        ("Altitude", "200 & 400 ft AGL", [None]),
    ],
)
def test_SRS_FTR_011_altitudes_are_found_under_any_heading(document, heading, text, found):
    assert feet(proposals(document, **{heading: text})) == found


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("1.3 VS1, VA, 0.85 VMO", ("1.3 VS1", "VA", "0.85 VMO")),
        ("1.2 VS1(TO) & V2", ("1.2 VS1(TO)", "V2")),
        ("Cruise Power; Trim at VH & LRC", ("VH", "LRC")),
        ("28,000 ft; VH and LRC (15° bank release)", ("VH", "LRC")),
        ("1.2 VS, VY, VMO/MMO", ("1.2 VS", "VY", "VMO/MMO")),
        ("1.1 VS to VFE / VLE", None),
        ("75% MCP & MCL; Trim at VY", None),
    ],
)
def test_SRS_FTR_011_named_speeds_are_a_list(document, text, found):
    source = replace(document.requirements[0], conditions=({"ID": "X", "Speed": text},))
    assert value_lists(source).get((0, ListKind.SPEED)) == found


def test_SRS_FTR_011_a_list_can_stay_together(document):
    row = {
        "ID": "X",
        "Mode": "Dutch roll",
        "Weight": "MTOW & Light",
        "Altitude": "5,000 & 9,000 ft",
    }
    source = replace(document.requirements[0], conditions=(row, row))
    assert len(propose_points(source, "")) == 8
    points = propose_points(source, "", {(0, ListKind.ALTITUDE)})
    assert len(points) == 2 + 4  # only the first row changes
    assert feet(points)[:2] == [None, None]
    assert points[0].title == "Dutch roll, MTOW"
    assert "Altitude: 5,000 & 9,000 ft" in points[0].test_conditions


def test_a_test_is_named_after_its_high_speed_column(document):
    [point] = proposals(document, **{"High-Speed Test": "Upset Recovery (VDF/MDF)"})
    assert point.title == "Upset Recovery (VDF/MDF)"


def test_SRS_FTR_010_imported_requirements_are_submitted_once(
    requirements, points, program, items, engineer
):
    ids = requirements.submit_imported(program.id, items, engineer)
    stall, climb = (requirements.get(item) for item in ids)
    assert (stall.number, stall.status) == ("FTR-DEMO-TP-001", "Submitted")
    assert stall.source == "FTR-DEMO-001, FTR-DEMO-01 (Rev A)"
    assert (round(climb.content.alt_min_m), round(climb.content.alt_max_m)) == (1524, 4572)
    assert len(climb.proposed_points) == 6
    assert points.find(program.id) == []  # nothing until the requirement is accepted
    with pytest.raises(ValidationError, match="already in this program as FTR-DEMO-TP-001"):
        requirements.submit_imported(program.id, items, engineer)


def test_SRS_FTR_010_import_is_all_or_none(requirements, program, items, engineer):
    with pytest.raises(ValidationError, match="already in this program"):
        requirements.submit_imported(program.id, [items[0], items[0]], engineer)
    with pytest.raises(ValidationError, match="at least one"):
        requirements.submit_imported(program.id, [], engineer)
    assert requirements.find(program.id) == []


def test_SRS_TP_004_import_works_without_a_technique(
    requirements, points, program, items, engineer, fte
):
    blank = tuple(p.model_copy(update={"technique_code": ""}) for p in items[1].points)
    [climb] = requirements.submit_imported(program.id, [replace(items[1], points=blank)], engineer)
    requirements.start_review(climb, fte)
    requirements.accept(climb, fte)
    assert {point.content.technique_code for point in points.find(program.id)} == {""}


@pytest.fixture
def created(requirements, points, program, items, engineer, fte):
    """The points of the climb requirement, created by accepting it."""
    _, climb = requirements.submit_imported(program.id, items, engineer)
    requirements.start_review(climb, fte)
    requirements.accept(climb, fte)
    return points.find(program.id)


def test_SRS_FTR_012_accepting_creates_the_points(requirements, program, created):
    assert [point.number for point in created] == [f"FTR-DEMO-TP-002-{n:02d}" for n in range(1, 7)]
    assert {point.requirement_numbers for point in created} == {("FTR-DEMO-TP-002",)}
    assert {point.status.value for point in created} == {"Planned"}
    stall, climb = requirements.find(program.id)
    assert (climb.status, climb.proposed_points) == ("Planned", ())
    assert (stall.status, len(stall.proposed_points)) == ("Submitted", 3)


def test_SRS_FTR_013_tests_are_grouped_by_document(
    requirements, program, items, engineer, fte, ftr_required
):
    ids = requirements.submit_imported(program.id, items, engineer)
    typed = requirements.submit(program.id, RequirementInput(**ftr_required), engineer)
    imported, single = group_by_document(requirements.find(program.id))
    assert (imported.document, [test.id for test in imported.tests]) == (items[0].document, ids)
    assert (single.document, [test.id for test in single.tests]) == (None, [typed])
    assert imported.status is RequirementStatus.SUBMITTED

    requirements.start_review(ids[0], fte)
    requirements.return_to_requester(ids[0], "Add a weight for STL-02", fte)
    [imported, _] = group_by_document(requirements.find(program.id))
    assert imported.status is RequirementStatus.RETURNED


def test_SRS_PRG_006_a_document_counts_as_one_requirement(
    overview, requirements, program, items, engineer
):
    requirements.submit_imported(program.id, items, engineer)
    found = overview.get(program.id)
    assert found.requirement_total == 1
    assert found.requirement_counts[RequirementStatus.SUBMITTED] == 1


def test_SRS_FTR_014_document_is_accepted_without_its_returned_test(
    requirements, points, program, items, engineer, fte
):
    stall, climb = requirements.submit_imported(program.id, items, engineer)
    document = items[0].document
    requirements.start_document_review(program.id, document, fte)
    requirements.return_to_requester(stall, "Add a weight for STL-02", fte)
    requirements.accept_document(program.id, document, fte)
    assert requirements.get(stall).status is RequirementStatus.RETURNED
    assert requirements.get(climb).status is RequirementStatus.PLANNED
    assert len(points.find(program.id)) == 6
    with pytest.raises(ValidationError, match="no tests with status Under review"):
        requirements.accept_document(program.id, document, fte)


def test_SRS_FTR_014_document_is_accepted_whole_or_not_at_all(
    requirements, points, program, items, engineer, fte, monkeypatch
):
    ids = requirements.submit_imported(program.id, items, engineer)
    requirements.start_document_review(program.id, items[0].document, fte)
    add, calls = points.add, []

    def fail_on_second(*args):
        calls.append(args)
        if len(calls) == 2:
            raise ValidationError("Second test fails")
        return add(*args)

    monkeypatch.setattr(requirements._points, "add", fail_on_second)
    with pytest.raises(ValidationError, match="Second"):
        requirements.accept_document(program.id, items[0].document, fte)
    assert {requirements.get(item).status for item in ids} == {RequirementStatus.UNDER_REVIEW}
    assert points.find(program.id) == []


def test_SRS_FTR_012_returned_requirement_keeps_its_proposals(
    requirements, program, items, engineer, fte
):
    [stall] = requirements.submit_imported(program.id, items[:1], engineer)
    requirements.start_review(stall, fte)
    requirements.return_to_requester(stall, "Add a weight for STL-02", fte)
    content = requirements.get(stall).content.model_copy(update={"title": "Stall speeds"})
    requirements.resubmit(stall, content, engineer)
    assert len(requirements.get(stall).proposed_points) == 3


def test_SRS_CARD_001_card_starts_with_the_procedure(cards, created):
    values = cards.prefill(created[0].id)
    assert values["procedure_steps"].endswith("Slow.")
    assert "Sampling Rate: 20 Hz." in values["data_to_record"]


def test_SRS_TP_012_matrix_of_one_requirement_has_a_column_per_condition(created, tmp_path):
    matrix = build_matrix(created, UnitSystem.IMPERIAL, one_requirement=True)
    assert matrix.columns == (
        "Test point",
        "Requirements",
        "Condition",
        "Title",
        "Altitude",
        "This point",
        "Flight Segment",
        "Power",
        "Altitude & Speed",
        "Status",
    )
    first = dict(zip(matrix.columns, matrix.rows[0], strict=True))
    assert (first["Test point"], first["Altitude"], first["Power"]) == (
        "FTR-DEMO-TP-002-01",
        "5,000 ft",
        "MCL",
    )
    path = tmp_path / "matrix.csv"
    write_table_csv(path, matrix.columns, matrix.rows)
    assert len(path.read_text(encoding="utf-8").splitlines()) == 7


def test_SRS_TP_012_several_tests_share_the_condition_columns(created, new_point, points):
    typed = points.get(new_point(alt_m=3048))
    matrix = build_matrix([*created, typed], UnitSystem.IMPERIAL, one_requirement=False)
    shared = ("This point", "Test type", "Power and engines", "Altitude and speed", "Status")
    assert matrix.columns[-5:] == shared
    first, last = (dict(zip(matrix.columns, matrix.rows[row], strict=True)) for row in (0, -1))
    assert first["Power and engines"] == "MCL"  # the text of one heading, unchanged
    assert (last["Altitude"], last["Power and engines"]) == ("10,000 ft", "")


@pytest.fixture
def shared_cells(new_point, points):
    """The shared columns of one point that has the given conditions."""

    def cells(*lines):
        point = points.get(new_point(test_conditions="\n".join(lines)))
        matrix = build_matrix([point], UnitSystem.IMPERIAL, one_requirement=False)
        return dict(zip(matrix.columns, matrix.rows[0], strict=True))

    return cells


def test_SRS_TP_012_headings_that_share_a_cell_are_named(shared_cells):
    cells = shared_cells("Gross Weight: MTOW (100%)", "CG Position: Fwd Limit")
    assert cells["Weight and CG"] == "Gross Weight: MTOW (100%); CG Position: Fwd Limit"


def test_SRS_TP_012_unknown_headings_are_kept_in_other(shared_cells):
    cells = shared_cells("Runway: Dry", "Flap/Gear: TO / Up", "Smooth air")
    assert cells["Other"] == "Runway: Dry; Smooth air"
    assert cells["Configuration"] == "TO / Up"


@pytest.mark.parametrize(
    ("heading", "column"),
    [
        ("Dynamic Mode", "Test type"),
        ("High-Speed Test", "Test type"),
        ("Maneuver / Transition", "Test type"),
        ("AFCS / Yaw Damper", "Configuration"),
        ("Power & Trim Speed (VTRIM)", "Power and engines"),
        ("Power / Speed Points", "Altitude and speed"),
        ("Ambient & Entry Technique", "Altitude and speed"),
        ("W/δ (Weight / Pressure Ratio)", "Weight and CG"),
        ("Deceleration Configuration", "Other"),
        ("Sideslip Range", "Other"),
    ],
)
def test_SRS_TP_012_column_follows_the_words_of_the_heading(heading, column):
    assert condition_group(heading) == column


def test_SRS_TP_012_repeated_heading_keeps_every_text(shared_cells):
    cells = shared_cells("This point: 5,000 ft", "This point: VY")
    assert cells["This point"] == "5,000 ft; VY"


@pytest.mark.parametrize(
    ("document_id", "name"),
    [
        ("FTR-PERF-TP-TC-2026-001 (Rev B)", "FTR-PERF-TC"),
        ("FTR-CHAR-TC-001 Rev 2", "FTR-CHAR-TC"),
        ("ftr-demo-01", "FTR-DEMO"),
        ("2026-001", ""),
    ],
)
def test_SRS_FTR_010_short_name_is_proposed_from_the_document_id(document_id, name):
    assert short_name(document_id) == name


def test_SRS_FTR_002_test_number_is_the_one_in_the_document(document):
    assert number_tests(document) == {"FTR-DEMO-001": 1, "FTR-DEMO-002": 2}
    first, second = document.requirements

    def numbers(*references):
        tests = zip((first, second), references, strict=True)
        renamed = tuple(replace(test, reference=reference) for test, reference in tests)
        return list(number_tests(replace(document, requirements=renamed)).values())

    assert numbers("FTR-DEMO-003", "FTR-DEMO-007") == [3, 7]
    assert numbers("FTR-PERF-001", "FTR-CHAR-001") == [1, 2]  # both are number 1


def test_SRS_FTR_010_short_name_belongs_to_one_document(requirements, program, items, engineer):
    stall, climb = items
    with pytest.raises(ValidationError, match="must start with a letter"):
        requirements.submit_imported(program.id, [replace(stall, short_name="1 / 2")], engineer)
    requirements.submit_imported(program.id, [replace(stall, short_name=" ftr-demo ")], engineer)
    assert requirements.document_names(program.id) == {stall.document: "FTR-DEMO"}
    with pytest.raises(ValidationError, match="is FTR-DEMO in this program"):
        requirements.submit_imported(program.id, [replace(climb, short_name="FTR-X")], engineer)
    other = replace(stall, document="FTR-DEMO-01 (Rev B)")
    with pytest.raises(ValidationError, match="already has the requirement ID FTR-DEMO"):
        requirements.submit_imported(program.id, [other], engineer)
    requirements.submit_imported(program.id, [climb], engineer)  # the rest of the document
    numbers = [item.number for item in requirements.find(program.id)]
    assert numbers == ["FTR-DEMO-TP-001", "FTR-DEMO-TP-002"]


def test_SRS_FTR_015_edited_test_keeps_its_proposed_points(requirements, program, items, engineer):
    [stall] = requirements.submit_imported(program.id, items[:1], engineer)
    before = requirements.get(stall)
    requirements.update(stall, before.content.model_copy(update={"title": "Stalls"}), engineer)
    after = requirements.get(stall)
    assert (after.number, after.content.title) == (before.number, "Stalls")
    assert after.proposed_points == before.proposed_points


def test_SRS_FTR_016_document_is_deleted_whole_and_can_be_imported_again(
    requirements, program, items, engineer, fte
):
    document = items[0].document
    stall, _ = requirements.submit_imported(program.id, items, engineer)
    requirements.delete_document(program.id, document, engineer)
    assert requirements.find(program.id) == []
    again, climb = requirements.submit_imported(program.id, items, engineer)
    assert again != stall
    assert requirements.get(again).number == "FTR-DEMO-TP-001"

    requirements.start_review(climb, fte)
    with pytest.raises(ValidationError, match="FTR-DEMO-TP-002 is Under review"):
        requirements.delete_document(program.id, document, engineer)
    assert len(requirements.find(program.id)) == 2  # all or none
