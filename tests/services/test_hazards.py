import pytest

from ftms.domain.errors import ArchivedProgramError, InvalidTransitionError, ValidationError
from ftms.domain.people import Actor, Role
from ftms.domain.risk import Probability, RiskLevel, Severity
from ftms.domain.statuses import FthaStatus, TestPointStatus
from ftms.services import coverage
from ftms.services.inputs import (
    ConfigurationInput,
    FthaInput,
    HazardInput,
    LimitsInput,
)

HAZARD = HazardInput(
    description="Loss of control",
    mitigations="Minimum altitude",
    severity_before=Severity.CATASTROPHIC,
    probability_before=Probability.REMOTE,
    severity_after=Severity.CATASTROPHIC,
    probability_after=Probability.EXTREMELY_IMPROBABLE,
)


@pytest.fixture
def point(new_point, program):
    return new_point(alt_m=4000, speed=120, configuration_id=program.configuration_id)


@pytest.fixture
def ftha(hazards, program, point, fte):
    return hazards.create(program.id, FthaInput(title="Stalls", point_ids=(point,)), fte)


@pytest.fixture
def submitted(hazards, ftha, fte):
    hazards.add_hazard(ftha, HAZARD, fte)
    hazards.submit(ftha, fte)
    return ftha


@pytest.fixture
def approved(hazards, submitted, approver):
    hazards.approve(submitted, approver)
    return submitted


def test_SRS_HA_002_new_analysis(hazards, points, ftha, point, fte):
    found = hazards.get(ftha)
    assert (found.label, found.techniques, found.status) == ("THA-001 rev 0", ("STALL",), "Draft")
    assert (found.author, found.approver) == (fte.name, None)
    assert [item.id for item in found.points] == [point]


def test_SRS_HA_001_fte_chooses_points_and_each_has_one_analysis(
    hazards, program, ftha, point, new_point, fte
):
    other, free = new_point(technique_code="LEVEL"), new_point(technique_code="")
    hazards.update(ftha, FthaInput(title="x", point_ids=(point, other)), fte)
    assert hazards.get(ftha).techniques == ("LEVEL", "STALL")
    reasons = {reason for item in hazards.suggestions(ftha) for reason in item.reasons}
    assert {"Technique: LEVEL", "Technique: STALL"} <= reasons
    with pytest.raises(ValidationError, match="already covered by THA-001"):
        hazards.create(program.id, FthaInput(title="x", point_ids=(point,)), fte)
    with pytest.raises(ValidationError, match="at least one"):
        hazards.create(program.id, FthaInput(title="x", point_ids=()), fte)
    assert [item.id for item in hazards.available_points(program.id)] == [free]


def test_SRS_HA_004_missing_techniques_are_stated(hazards, program, ftha, point, new_point, fte):
    assert hazards.suggestion_gaps(ftha) == []
    others = (new_point(technique_code=""), new_point(technique_code="Spin"))
    hazards.update(ftha, FthaInput(title="x", point_ids=(point, *others)), fte)
    unnamed, unknown = hazards.suggestion_gaps(ftha)
    assert unnamed.startswith("1 of 3 test points have no technique")
    assert unknown == "The hazard library has no hazards for: Spin."
    assert "Technique: STALL" in hazards.suggestions(ftha)[0].reasons


def test_SRS_HA_004_suggestions_match_technique_and_region(
    hazards, programs, program, ftha, point, points, fte
):
    limits = LimitsInput(vmo_kcas=340, mmo=0.82, max_alt_m=12000, stall_speed_kcas=100)
    programs.set_limits(program.id, limits, fte)

    def found():
        return {s.hazard.description: s.reasons for s in hazards.suggestions(ftha)}

    first = found()
    assert next(iter(first.values())) == ("Technique: STALL",)
    assert first["Unintended stall"] == ("Region: low speed",)
    assert first["Bird strike"] == ("All techniques",)
    assert "Flutter or high speed vibration" not in first
    assert "Tail strike" not in first

    points.update(point, points.get(point).content.model_copy(update={"speed": None}), fte)
    assert found()["Flutter or high speed vibration"] == ("Region unknown: high speed",)


def test_SRS_HA_005_library_hazard_is_copied_with_its_version(hazards, ftha, fte):
    source = hazards.suggestions(ftha)[0].hazard
    hazards.add_from_library(ftha, [source.id, source.id], fte)
    [copy] = hazards.get(ftha).hazards
    assert (copy.library_hazard_id, copy.library_version) == (source.id, 1)
    assert copy.content.mitigations == source.mitigations
    assert copy.risk_before is not None and copy.risk_after is None
    assert source.id not in {item.hazard.id for item in hazards.suggestions(ftha)}


def test_SRS_HA_006_hazards_can_be_added_edited_and_removed(hazards, ftha, fte):
    hazards.add_hazard(ftha, HAZARD, fte)
    [hazard] = hazards.get(ftha).hazards
    changed = HAZARD.model_copy(update={"causes": "Sideslip"})
    hazards.update_hazard(hazard.id, changed, fte)
    assert hazards.get(ftha).hazards[0].content == changed
    hazards.remove_hazard(hazard.id, fte)
    assert hazards.get(ftha).hazards == ()


def test_SRS_HA_003_risk_cannot_rise_after_mitigation(hazards, ftha, fte):
    worse = HAZARD.model_copy(
        update={"severity_before": Severity.MINOR, "probability_after": Probability.FREQUENT}
    )
    with pytest.raises(ValidationError, match="cannot be higher"):
        hazards.add_hazard(ftha, worse, fte)
    assert hazards.get(ftha).hazards == ()


def test_SRS_HA_008_overall_risk_can_only_be_raised(hazards, ftha, point, fte):
    assert hazards.get(ftha).overall_risk is None
    hazards.add_hazard(ftha, HAZARD, fte)  # High before, Medium after mitigation
    assert hazards.get(ftha).overall_risk is RiskLevel.MEDIUM
    for chosen, expected in ((RiskLevel.LOW, RiskLevel.MEDIUM), (RiskLevel.HIGH, RiskLevel.HIGH)):
        content = FthaInput(title="Stalls", point_ids=(point,), raised_risk=chosen)
        hazards.update(ftha, content, fte)
        assert hazards.get(ftha).overall_risk is expected


def test_SRS_HA_010_incomplete_analysis_cannot_be_submitted(hazards, ftha, fte):
    with pytest.raises(ValidationError, match="at least one hazard"):
        hazards.submit(ftha, fte)
    hazards.add_hazard(ftha, HazardInput(description="Bird strike"), fte)
    hazards.update(ftha, FthaInput(title="Stalls", point_ids=()), fte)
    with pytest.raises(ValidationError) as error:
        hazards.submit(ftha, fte)
    assert error.value.problems == (
        "Add at least one test point.",
        "Bird strike: add a mitigation.",
        "Bird strike: rate the risk before and after mitigation.",
    )


def test_SRS_HA_011_contributors_and_other_roles_cannot_approve(hazards, submitted, point, fte):
    with pytest.raises(ValidationError, match="acting as Approver"):
        hazards.approve(submitted, Actor("Alex Approver", Role.FTE))
    for name in (fte.name, fte.name.upper(), fte.name.replace(" ", "  ")):
        with pytest.raises(ValidationError, match="someone else"):
            hazards.approve(submitted, Actor(name, Role.APPROVER))
    assert hazards.get(submitted).status is FthaStatus.SUBMITTED


def test_SRS_HA_011_someone_who_only_edited_cannot_approve(hazards, ftha, engineer, fte):
    hazards.add_hazard(ftha, HAZARD, engineer)
    hazards.submit(ftha, fte)
    with pytest.raises(ValidationError, match="someone else"):
        hazards.approve(ftha, Actor(engineer.name, Role.APPROVER))


def test_SRS_TP_006_approval_and_revision_move_the_points(
    hazards, points, approved, point, approver, fte
):
    found = hazards.get(approved)
    assert (found.approver, found.approved_at is not None) == (approver.name, True)
    assert points.get(point).status is TestPointStatus.READY
    hazards.revise(approved, fte)
    assert points.get(point).status is TestPointStatus.PLANNED


@pytest.mark.parametrize(
    ("status", "expected"), [("Scheduled", "Planned"), ("Flown", "Flown"), ("Cleared", "Cleared")]
)
def test_SRS_TP_006_revision_leaves_flown_points(
    hazards, points, approved, point, set_status, status, expected, fte
):
    set_status(point, status)
    hazards.revise(approved, fte)
    assert points.get(point).status == expected


def test_SRS_HA_009_rejection_needs_a_reason_and_leads_to_draft(hazards, submitted, approver, fte):
    with pytest.raises(ValidationError, match="at least 10"):
        hazards.reject(submitted, "No", approver)
    hazards.reject(submitted, "Add the spin hazard, please.", approver)
    assert hazards.get(submitted).rejection_reason == "Add the spin hazard, please."
    with pytest.raises(InvalidTransitionError):
        hazards.submit(submitted, fte)
    hazards.reopen(submitted, fte)
    hazards.submit(submitted, fte)
    assert hazards.get(submitted).status is FthaStatus.SUBMITTED


def test_SRS_HA_012_approved_analysis_is_read_only(hazards, approved, point, approver, fte):
    [hazard] = hazards.get(approved).hazards
    for action in (
        lambda: hazards.update(approved, FthaInput(title="x", point_ids=(point,)), fte),
        lambda: hazards.add_hazard(approved, HAZARD, fte),
        lambda: hazards.update_hazard(hazard.id, HAZARD, fte),
        lambda: hazards.remove_hazard(hazard.id, fte),
        lambda: hazards.add_from_library(approved, [1], fte),
    ):
        with pytest.raises(ValidationError, match="cannot change"):
            action()
    with pytest.raises(InvalidTransitionError):
        hazards.reopen(approved, fte)


def test_SRS_HA_012_new_revision_keeps_the_old_one_as_approved(
    hazards, points, program, approved, point, approver, fte
):
    before = hazards.get(approved)
    new = hazards.revise(approved, fte)
    points.update(point, points.get(point).content.model_copy(update={"alt_m": 9000}), fte)
    [hazard] = hazards.get(new).hazards
    hazards.remove_hazard(hazard.id, fte)

    old = hazards.get(approved)
    assert (old.status, old.is_current, old.hazards) == ("Approved", False, before.hazards)
    assert old.points[0].content.alt_m == 4000  # what the approver saw
    assert (hazards.get(new).label, hazards.get(new).status) == ("THA-001 rev 1", "Draft")
    assert hazards.get(new).points[0].content.alt_m == 9000
    assert [item.id for item in hazards.find(program.id)] == [new]
    assert [item.id for item in hazards.find(program.id, include_old=True)] == [new, approved]
    with pytest.raises(ValidationError, match="current, approved"):
        hazards.revise(approved, fte)


def test_SRS_TP_010_conditions_are_locked_while_submitted(
    hazards, points, submitted, point, approver, fte
):
    content = points.get(point).content
    with pytest.raises(ValidationError, match="waits for approval"):
        points.update(point, content.model_copy(update={"speed": 110}), fte)
    points.update(point, content.model_copy(update={"notes": "Smooth air"}), fte)
    hazards.reject(submitted, "Lower the speed, please.", approver)
    points.update(point, content.model_copy(update={"speed": 110}), fte)


def test_SRS_TP_011_covered_point_cannot_be_deleted(points, ftha, point, fte):
    with pytest.raises(ValidationError, match="part of THA-001"):
        points.delete(point, fte)


def test_SRS_PRG_002_configuration_is_locked_by_a_submitted_analysis(
    hazards, programs, program, ftha, approver, fte
):
    changed = ConfigurationInput(name="Clean", description="Gear down")
    programs.update_configuration(program.configuration_id, changed, fte)  # still a draft
    hazards.add_hazard(ftha, HAZARD, fte)
    hazards.submit(ftha, fte)
    for _ in range(2):
        with pytest.raises(ValidationError, match="used in THA-001"):
            programs.update_configuration(program.configuration_id, changed, fte)
        if hazards.get(ftha).status is FthaStatus.SUBMITTED:
            hazards.approve(ftha, approver)


def test_SRS_HA_007_matrix_change_reaches_drafts_only(
    hazards, programs, program, submitted, new_point, approver, fte
):
    draft = hazards.create(program.id, FthaInput(title="B", point_ids=(new_point(),)), fte)
    hazards.add_hazard(draft, HAZARD, fte)
    matrix = dict.fromkeys(programs.risk_matrix(program.id), RiskLevel.HIGH)
    programs.set_risk_matrix(program.id, matrix, fte)
    assert hazards.get(draft).overall_risk is RiskLevel.HIGH
    assert hazards.get(submitted).overall_risk is RiskLevel.MEDIUM
    hazards.reject(submitted, "Rate it again, please.", approver)
    hazards.reopen(submitted, fte)
    assert hazards.get(submitted).overall_risk is RiskLevel.HIGH


def test_SRS_SEQ_003_reason_names_the_analysis_that_is_not_approved(
    sessions, hazards, new_point, program, point, approver, fte
):
    def why():
        with sessions() as session:
            return coverage.why_not_approved(session, point)

    assert why() == "FTR-001-01 is not covered by a hazard analysis."
    ftha = hazards.create(program.id, FthaInput(title="Stalls", point_ids=(point,)), fte)
    hazards.add_hazard(ftha, HAZARD, fte)
    assert why() == "FTR-001-01 is covered by THA-001 rev 0, which is Draft."
    hazards.submit(ftha, fte)
    assert why().endswith("which is Submitted.")
    hazards.approve(ftha, approver)
    assert why() is None
    hazards.revise(ftha, fte)
    assert why() == "FTR-001-01 is covered by THA-001 rev 1, which is Draft."


def test_archived_program_cannot_change_analyses(hazards, programs, program, submitted, approver):
    programs.archive(program.id, approver)
    with pytest.raises(ArchivedProgramError):
        hazards.approve(submitted, approver)
