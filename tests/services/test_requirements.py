import pytest

from ftms.domain.errors import ArchivedProgramError, InvalidTransitionError, ValidationError
from ftms.domain.statuses import RequirementStatus
from ftms.domain.units import UnitSystem
from ftms.services.inputs import ConfigurationInput, LimitsInput, RequirementInput

REASON = "The altitude range is missing a build-up."


@pytest.fixture
def content(ftr_values):
    return RequirementInput(**ftr_values)


@pytest.fixture
def ftr(requirements, program, content, engineer):
    return requirements.submit(program.id, content, engineer)


def test_SRS_FTR_001_requirement_is_stored_with_all_its_fields(
    requirements, program, ftr_values, engineer
):
    content = RequirementInput(**ftr_values, cert_reference="CS 25.119")
    stored = requirements.get(requirements.submit(program.id, content, engineer))
    assert stored.content == content
    assert stored.configuration_name == "Clean"
    assert stored.status is RequirementStatus.SUBMITTED


def test_requirement_needs_a_configuration_of_its_own_program(
    requirements, programs, program, other_program, ftr_values, engineer
):
    other = other_program
    foreign = programs.add_configuration(other, ConfigurationInput(name="Clean"), engineer)
    content = RequirementInput(**{**ftr_values, "configuration_id": foreign})
    with pytest.raises(ValidationError, match="configuration of this program"):
        requirements.submit(program.id, content, engineer)


def test_SRS_FTR_002_numbers_count_up_within_each_program(
    requirements, programs, program, other_program, ftr_values, content, engineer
):
    for _ in range(2):
        requirements.submit(program.id, content, engineer)
    other = other_program
    configuration = programs.add_configuration(other, ConfigurationInput(name="A"), engineer)
    values = {**ftr_values, "configuration_id": configuration}
    requirements.submit(other, RequirementInput(**values), engineer)

    assert [item.number for item in requirements.find(program.id)] == ["FTR-001", "FTR-002"]
    assert [item.number for item in requirements.find(other)] == ["FTR-001"]


def test_SRS_FTR_003_review_return_edit_and_accept(requirements, ftr, content, engineer, fte):
    requirements.start_review(ftr, fte)
    requirements.return_to_requester(ftr, REASON, fte)
    assert requirements.get(ftr).return_reason == REASON

    edited = content.model_copy(update={"alt_max_m": 7000.0})
    requirements.resubmit(ftr, edited, engineer)
    stored = requirements.get(ftr)
    assert (stored.status, stored.content) == (RequirementStatus.SUBMITTED, edited)
    assert stored.return_reason is None

    requirements.start_review(ftr, fte)
    requirements.accept(ftr, fte)
    assert requirements.get(ftr).status is RequirementStatus.ACCEPTED


def test_SRS_FTR_003_steps_cannot_be_skipped(requirements, ftr, content, engineer, fte):
    edited = content.model_copy(update={"title": "Edited"})
    for change in (
        lambda: requirements.accept(ftr, fte),
        lambda: requirements.return_to_requester(ftr, REASON, fte),
        lambda: requirements.resubmit(ftr, edited, engineer),
    ):
        with pytest.raises(InvalidTransitionError):
            change()
    assert requirements.get(ftr).content == content
    assert len(requirements.history(ftr)) == 1


def test_SRS_FTR_003_returned_requirement_must_be_edited_first(
    requirements, ftr, content, engineer, fte
):
    requirements.start_review(ftr, fte)
    requirements.return_to_requester(ftr, REASON, fte)
    with pytest.raises(ValidationError, match="Change the requirement"):
        requirements.resubmit(ftr, content, engineer)
    assert requirements.get(ftr).status is RequirementStatus.RETURNED


def test_SRS_FTR_004_return_reason_needs_10_characters(requirements, ftr, fte):
    requirements.start_review(ftr, fte)
    with pytest.raises(ValidationError, match="at least 10"):
        requirements.return_to_requester(ftr, "  012345678  ", fte)
    assert requirements.get(ftr).status is RequirementStatus.UNDER_REVIEW
    requirements.return_to_requester(ftr, "0123456789", fte)
    assert requirements.get(ftr).status is RequirementStatus.RETURNED


@pytest.mark.parametrize(
    ("limits", "warning"),
    [
        ({"max_alt_m": 5000}, "Altitude 6,000 m is above the maximum (5,000 m)."),
        ({"vmo_kcas": 280}, "Speed 300 KCAS is above Vmo (280 KCAS)."),
        ({"max_weight_kg": 19000}, "Weight 20,000 kg is above the maximum (19,000 kg)."),
        ({"min_weight_kg": 21000}, "Weight 20,000 kg is below the minimum (21,000 kg)."),
        ({"cg_fwd_pct_mac": 26}, "CG 25 % MAC is below the forward limit (26 % MAC)."),
        ({"cg_aft_pct_mac": 24}, "CG 25 % MAC is above the aft limit (24 % MAC)."),
        ({"mmo": 0.5}, None),
        ({"max_alt_m": 6000, "vmo_kcas": 300, "max_weight_kg": 20000}, None),
        ({}, None),
    ],
)
def test_SRS_FTR_008_warns_outside_the_program_limits(
    requirements, programs, program, content, fte, limits, warning
):
    programs.set_limits(program.id, LimitsInput(**limits), fte)
    expected = [] if warning is None else [warning]
    assert requirements.limit_warnings(program.id, content) == expected


def test_SRS_FTR_008_mach_is_compared_with_mmo(requirements, programs, program, ftr_values, fte):
    programs.set_limits(program.id, LimitsInput(vmo_kcas=0.1, mmo=0.8), fte)
    values = {**ftr_values, "speed_type": "Mach", "speed_min": 0.6, "speed_max": 0.85}
    warnings = requirements.limit_warnings(program.id, RequirementInput(**values))
    assert warnings == ["Speed Mach 0.85 is above Mmo (Mach 0.8)."]


def test_SRS_PRG_005_warnings_use_the_program_units(requirements, programs, program, content, fte):
    details = programs.get(program.id).details
    imperial = details.model_copy(update={"unit_system": UnitSystem.IMPERIAL})
    programs.update(program.id, imperial, fte)
    programs.set_limits(program.id, LimitsInput(max_alt_m=3048), fte)
    [warning] = requirements.limit_warnings(program.id, content)
    assert warning == "Altitude 19,685 ft is above the maximum (10,000 ft)."


def test_SRS_DATA_002_every_status_change_is_audited(requirements, ftr, engineer, fte):
    requirements.start_review(ftr, fte)
    requirements.return_to_requester(ftr, REASON, fte)
    history = requirements.history(ftr)
    assert [
        (item.old_value, item.new_value, item.user_name, item.user_role, item.comment)
        for item in history
    ] == [
        (None, "Submitted", engineer.name, engineer.role, None),
        ("Submitted", "Under review", fte.name, fte.role, None),
        ("Under review", "Returned", fte.name, fte.role, REASON),
    ]
    assert all(item.timestamp.utcoffset().total_seconds() == 0 for item in history)


def test_requirements_can_be_filtered_by_status(requirements, program, content, engineer, fte):
    first = requirements.submit(program.id, content, engineer)
    requirements.submit(program.id, content, engineer)
    requirements.start_review(first, fte)
    found = requirements.find(program.id, RequirementStatus.UNDER_REVIEW)
    assert [item.id for item in found] == [first]


def test_SRS_FTR_008_unspecified_conditions_are_not_checked(
    requirements, programs, program, ftr_required, fte
):
    limits = LimitsInput(vmo_kcas=1, max_alt_m=1, max_weight_kg=1, cg_aft_pct_mac=1)
    programs.set_limits(program.id, limits, fte)
    assert requirements.limit_warnings(program.id, RequirementInput(**ftr_required)) == []


def test_SRS_FTR_008_half_filled_ranges_are_still_checked(
    requirements, programs, program, ftr_required, fte
):
    programs.set_limits(program.id, LimitsInput(vmo_kcas=250, max_alt_m=5000), fte)
    content = RequirementInput(**ftr_required, alt_min_m=6000, speed_min=300)
    assert len(requirements.limit_warnings(program.id, content)) == 2


def test_SRS_FTR_001_requirement_without_conditions_is_stored(
    requirements, program, ftr_required, engineer
):
    content = RequirementInput(**ftr_required)
    stored = requirements.get(requirements.submit(program.id, content, engineer))
    assert (stored.content, stored.configuration_name) == (content, None)


def test_SRS_FTR_015_submitted_requirement_can_be_edited(requirements, ftr, content, engineer, fte):
    edited = content.model_copy(update={"title": "Corrected", "alt_max_m": 7000.0})
    requirements.update(ftr, edited, fte)
    stored = requirements.get(ftr)
    assert (stored.number, stored.status, stored.content) == ("FTR-001", "Submitted", edited)
    _, entry = requirements.history(ftr)
    assert (entry.new_value, entry.user_name) == ("Edited", fte.name)
    assert entry.comment == "Changed: Title, Maximum altitude"

    requirements.update(ftr, edited, fte)  # nothing changed, so nothing is logged
    assert len(requirements.history(ftr)) == 2


def test_SRS_FTR_015_edit_and_delete_stop_when_the_review_starts(
    requirements, ftr, content, engineer, fte
):
    edited = content.model_copy(update={"title": "Edited"})

    def refused(status):
        with pytest.raises(ValidationError, match=f"is {status}, so it cannot be edited"):
            requirements.update(ftr, edited, engineer)
        with pytest.raises(ValidationError, match=f"is {status}, so it cannot be deleted"):
            requirements.delete(ftr, engineer)

    requirements.start_review(ftr, fte)
    refused("Under review")
    requirements.return_to_requester(ftr, REASON, fte)
    refused("Returned")
    requirements.resubmit(ftr, edited, engineer)
    requirements.start_review(ftr, fte)
    requirements.accept(ftr, fte)
    refused("Accepted")
    assert requirements.get(ftr).content == edited


def test_SRS_FTR_016_deleted_id_and_history_are_not_reused(
    requirements, sessions, program, content, engineer, fte
):
    first, second = (requirements.submit(program.id, content, engineer) for _ in range(2))
    requirements.delete(second, fte)
    third = requirements.submit(program.id, content, engineer)
    assert third not in (first, second)
    assert [item.number for item in requirements.find(program.id)] == ["FTR-001", "FTR-003"]
    assert len(requirements.history(third)) == 1  # not the history of the deleted one
    deleted = requirements.history(second)[-1]
    assert (deleted.old_value, deleted.new_value) == ("Submitted", "Deleted")
    assert deleted.comment == f"FTR-002: {content.title}"
    assert deleted.user_name == fte.name


def test_archived_program_cannot_edit_or_delete_requirements(
    requirements, programs, program, ftr, content, fte
):
    programs.archive(program.id, fte)
    edited = content.model_copy(update={"title": "Edited"})
    for change in (
        lambda: requirements.update(ftr, edited, fte),
        lambda: requirements.delete(ftr, fte),
    ):
        with pytest.raises(ArchivedProgramError):
            change()


def test_SRS_FTR_001_own_discipline_is_offered_from_then_on(
    requirements, program, ftr, content, engineer
):
    def submit(name):
        values = content.model_copy(update={"discipline": name})
        return requirements.get(requirements.submit(program.id, values, engineer))

    assert "Flight characteristics" not in requirements.disciplines()
    assert submit("Flight characteristics").content.discipline == "Flight characteristics"
    assert submit("flight  CHARACTERISTICS").content.discipline == "Flight characteristics"
    assert submit("performance").content.discipline == "Performance"
    assert requirements.disciplines() == [
        "Aerodynamics",
        "Flight characteristics",
        "Performance",
        "Propulsion",
        "Structures",
        "Systems",
    ]
