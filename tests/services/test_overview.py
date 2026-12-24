from ftms.domain.statuses import RequirementStatus
from ftms.services.inputs import ProgramInput, RequirementInput


def test_SRS_PRG_006_counts_requirements_by_status(
    overview, requirements, program, ftr_required, fte
):
    content = RequirementInput(**ftr_required)
    first = requirements.submit(program.id, content, fte)
    requirements.submit(program.id, content, fte)
    requirements.start_review(first, fte)

    found = overview.get(program.id)
    assert found.requirement_total == 2
    assert found.requirement_counts == {
        **dict.fromkeys(RequirementStatus, 0),
        RequirementStatus.SUBMITTED: 1,
        RequirementStatus.UNDER_REVIEW: 1,
    }


def test_SRS_PRG_006_latest_activity_is_newest_first_and_per_program(
    overview, programs, requirements, program, ftr_required, engineer, fte
):
    details = ProgramInput(name="Other", aircraft_type="DX-2", aircraft_serial="SN 002")
    other = programs.create(details, engineer)
    content = RequirementInput(**ftr_required)
    # Record IDs 1 and 2 exist in both tables, so a mix-up between tables would show here.
    requirements.submit(other, content, engineer)
    ftr = requirements.submit(program.id, content, engineer)
    requirements.start_review(ftr, fte)

    latest = [
        (item.subject, item.status, item.user_name) for item in overview.get(program.id).latest
    ]
    assert latest == [
        ("FTR-001: Level acceleration", "Under review", fte.name),
        ("FTR-001: Level acceleration", "Submitted", engineer.name),
        ("Program", "Active", fte.name),
    ]
    assert len(overview.get(program.id, latest=1).latest) == 1
