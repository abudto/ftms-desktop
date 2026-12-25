import pytest
from sqlalchemy import select

from ftms.data.program_models import AuditRow
from ftms.domain.errors import ArchivedProgramError, NotFoundError, ValidationError
from ftms.domain.statuses import RequirementStatus, TestPointStatus
from ftms.services.inputs import LimitsInput, PointInput, RequirementInput, build
from ftms.services.test_points import MAX_GRID, grid, prefill


@pytest.fixture
def content(accepted):
    return PointInput(
        requirement_ids=(accepted,), technique_code="STALL", title="Stall, clean", alt_m=4000
    )


@pytest.fixture
def new_requirement(requirements, program, ftr_required, fte):
    def submit(accept=True):
        ftr = requirements.submit(program.id, RequirementInput(**ftr_required), fte)
        if accept:
            requirements.start_review(ftr, fte)
            requirements.accept(ftr, fte)
        return ftr

    return submit


def test_SRS_TP_001_single_values_are_prefilled_and_ranges_are_not(ftr_values):
    values = prefill(RequirementInput(**{**ftr_values, "speed_min": 200, "speed_max": 200}))
    assert values["alt_m"] is None  # 3000 to 6000 m
    assert values["speed"] == 200
    assert (values["weight_kg"], values["cg_pct_mac"]) == (20000, 25)
    assert values["data_requirements"] == "Airspeed, altitude, fuel flow"


def test_SRS_TP_002_ids_count_per_requirement_and_are_not_reused(points, program, content, fte):
    level = content.model_copy(update={"technique_code": "LEVEL"})
    first, second, _ = points.create(program.id, [content, content, level], fte)
    assert [p.number for p in points.find(program.id)] == [
        "FTR-001-01",
        "FTR-001-02",
        "FTR-001-03",
    ]

    points.delete(second, fte)
    [third] = points.create(program.id, [content], fte)
    assert points.get(third).number == "FTR-001-04"
    assert third != second
    assert len(points.history(third)) == 1  # not the history of the deleted point
    assert points.get(first).content == content
    assert points.get(first).status is TestPointStatus.PLANNED


def test_SRS_TP_002_technique_can_change_but_the_id_stays(points, program, content, fte):
    [point] = points.create(program.id, [content], fte)
    number = points.get(point).number
    points.update(point, content.model_copy(update={"technique_code": "Spin"}), fte)
    assert (points.get(point).number, points.get(point).content.technique_code) == (number, "Spin")


def test_SRS_TP_003_a_point_needs_a_requirement(content):
    with pytest.raises(ValidationError, match="At least one requirement"):
        build(PointInput, **{**content.model_dump(), "requirement_ids": ()})


def test_SRS_TP_003_requirement_must_be_of_this_program(points, other_program, content, fte):
    other = other_program
    with pytest.raises(ValidationError, match="requirements of this program"):
        points.create(other, [content], fte)


def test_SRS_TP_004_technique_is_optional_and_in_own_words(points, program, content, fte):
    def create(technique):
        values = content.model_copy(update={"technique_code": technique})
        return points.get(points.create(program.id, [values], fte)[0]).content.technique_code

    assert create("") == ""
    assert create("Dutch roll") == "Dutch roll"
    assert create("DUTCH  ROLL") == "Dutch roll"
    assert create("stall") == "STALL"  # the code or the name of a technique in the list
    [stall] = [item for item in points.techniques() if item.code == "STALL"]
    assert create(stall.name.upper()) == "STALL"
    names = [item.name for item in points.techniques()]
    assert names.count("Dutch roll") == 1
    assert "" not in names


def test_SRS_FTR_005_first_point_makes_the_requirement_planned(
    points, requirements, program, accepted, content, fte
):
    points.create(program.id, [content, content], fte)
    assert requirements.get(accepted).status is RequirementStatus.PLANNED
    statuses = [entry.new_value for entry in requirements.history(accepted)]
    assert statuses.count("Planned") == 1


def test_SRS_FTR_007_unaccepted_requirement_cannot_have_points(
    points, requirements, program, content, new_requirement, fte
):
    submitted = new_requirement(accept=False)
    both = content.model_copy(update={"requirement_ids": (*content.requirement_ids, submitted)})
    with pytest.raises(ValidationError, match="Only an accepted requirement"):
        points.create(program.id, [content, both], fte)
    # All or none: nothing is left of the first point either.
    assert points.find(program.id) == []
    assert requirements.get(content.requirement_ids[0]).status is RequirementStatus.ACCEPTED
    assert submitted not in {item.id for item in requirements.plannable(program.id)}


def test_SRS_TP_010_planned_point_can_change(
    points, requirements, program, content, new_requirement, fte
):
    [point] = points.create(program.id, [content], fte)
    other = new_requirement()
    changed = content.model_copy(update={"alt_m": 5000, "requirement_ids": (other,)})
    points.update(point, changed, fte)
    assert points.get(point).content == changed
    assert points.get(point).requirement_numbers == ("FTR-002",)
    assert requirements.get(other).status is RequirementStatus.PLANNED


@pytest.mark.parametrize("status", [s for s in TestPointStatus if s is not TestPointStatus.PLANNED])
def test_SRS_TP_010_only_notes_change_after_planned(
    points, program, content, set_status, status, fte
):
    [point] = points.create(program.id, [content], fte)
    set_status(point, status)
    assert points.get(point).locked
    for change in ({"speed": 150}, {"alt_m": None}, {"title": "Other"}, {"runs_required": 2}):
        with pytest.raises(ValidationError, match="Only its notes"):
            points.update(point, content.model_copy(update={**change, "notes": "x"}), fte)
    noted = content.model_copy(update={"notes": "Smooth air needed"})
    points.update(point, noted, fte)
    assert points.get(point).content == noted


def test_SRS_TP_011_delete_only_while_planned_and_keep_the_audit(
    sessions, points, program, content, set_status, fte
):
    first, second = points.create(program.id, [content, content], fte)
    set_status(second, TestPointStatus.READY)
    with pytest.raises(ValidationError, match="cannot be deleted"):
        points.delete(second, fte)

    points.delete(first, fte)
    with pytest.raises(NotFoundError):
        points.get(first)
    with sessions() as session:
        query = select(AuditRow).where(
            AuditRow.table_name == "test_point", AuditRow.record_id == first
        )
        entries = [(e.old_value, e.new_value, e.comment) for e in session.scalars(query)]
    assert entries == [
        (None, "Planned", None),
        ("Planned", "Deleted", "FTR-001-01: Stall, clean"),
    ]


def test_SRS_TP_008_warns_outside_the_limits(points, programs, program, content, fte):
    limits = LimitsInput(vmo_kcas=340, mmo=0.82, max_alt_m=12000, max_weight_kg=20000)
    programs.set_limits(program.id, limits, fte)

    def warnings(**conditions):
        point = build(PointInput, **{**content.model_dump(), "alt_m": None, **conditions})
        [found] = points.limit_warnings(program.id, [point])
        return found

    assert warnings() == []
    assert warnings(alt_m=12000, speed=0.82, speed_type="Mach", weight_kg=20000) == []
    assert "above the maximum" in warnings(alt_m=12500)[0]
    assert "above Vmo" in warnings(speed=341)[0]
    assert "above Mmo" in warnings(speed=0.83, speed_type="Mach")[0]
    # Inside its own limit, but outside the other one at this altitude.
    assert "above Mmo" in warnings(alt_m=11900, speed=300)[0]
    assert "above Vmo" in warnings(alt_m=1000, speed=0.7, speed_type="Mach")[0]


def test_SRS_TP_009_grid_makes_every_combination(points, program, content, fte):
    contents = grid(content, [3000, 6000, 9000], [150, 200, 250, 300])
    ids = points.create(program.id, contents, fte)
    assert len(ids) == 12
    saved = {(p.content.alt_m, p.content.speed) for p in points.find(program.id)}
    assert len(saved) == 12 and (9000, 150) in saved


@pytest.mark.parametrize(
    ("altitudes", "speeds", "message"),
    [
        ([], [200], "at least one"),
        ([3000, 3000], [200], "listed twice"),
        (range(MAX_GRID + 1), [200], "up to 100"),
        ([3000], [-5], "Speed"),
        ([float("nan")], [200], "Altitude"),
    ],
)
def test_SRS_TP_009_grid_checks_its_input(content, altitudes, speeds, message):
    with pytest.raises(ValidationError, match=message):
        grid(content, altitudes, speeds)


def test_SRS_PRG_006_overview_shows_point_changes(points, overview, program, content, fte):
    points.create(program.id, [content], fte)
    subjects = [(item.subject, item.status) for item in overview.get(program.id).latest]
    assert ("FTR-001-01: Stall, clean", "Planned") in subjects


def test_archived_program_cannot_change_points(points, programs, program, content, fte):
    [point] = points.create(program.id, [content], fte)
    programs.archive(program.id, fte)
    for action in (
        lambda: points.create(program.id, [content], fte),
        lambda: points.update(point, content, fte),
        lambda: points.delete(point, fte),
    ):
        with pytest.raises(ArchivedProgramError):
            action()
