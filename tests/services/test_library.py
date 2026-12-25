import pytest

from ftms.domain.envelope import Region
from ftms.domain.errors import ValidationError
from ftms.domain.risk import Probability, Severity
from ftms.services.inputs import FthaInput, LibraryHazardInput
from ftms.services.library import content_of


def test_SRS_HL_006_library_starts_with_the_techniques(services):
    codes = {technique.code for technique in services.library.techniques()}
    assert codes == {"STALL", "ACCEL", "CLIMB", "TO", "LDG", "LEVEL", "SYS", "CAL", "PROP", "DIVE"}


@pytest.fixture
def content():
    return LibraryHazardInput(
        description="Icing",
        causes="Cloud",
        effects="Loss of lift",
        mitigations="Avoid cloud",
        emergency_procedures="Leave the icing area",
        severity=Severity.MAJOR,
        probability=Probability.REMOTE,
        techniques=("CLIMB", "LEVEL"),
        regions=(Region.LOW_SPEED,),
        phases=("Climb",),
        categories=("Business jet",),
        systems=("Airframe",),
    )


def test_SRS_HL_006_starter_library_covers_every_technique(library):
    hazards = library.hazards()
    covered = {code for hazard in hazards for code in hazard.techniques}
    assert covered == {"ALL", *(item.code for item in library.techniques())}
    for hazard in hazards:
        content_of(hazard)  # every starter hazard is complete


def test_SRS_HL_002_new_hazard_gets_the_next_id(library, content, fte):
    count = len(library.hazards())
    library.add(content, fte)
    added = library.hazards()[-1]
    assert (added.number, added.version) == (f"HL-{count + 1:04d}", 1)
    assert content_of(added) == content


def test_SRS_HL_003_own_technique_matches_its_points(
    library, hazards, program, new_point, content, fte
):
    named = content.model_copy(update={"techniques": ("Dutch roll", "climb", "Climb")})
    hazard = library.add(named, fte)
    assert library.hazards()[-1].techniques == ("CLIMB", "Dutch roll")
    assert "Dutch roll" in {item.code for item in library.techniques()}

    point = new_point(technique_code="dutch roll")
    ftha = hazards.create(program.id, FthaInput(title="x", point_ids=(point,)), fte)
    first = hazards.suggestions(ftha)[0]
    assert (first.hazard.id, first.reasons) == (hazard, ("Technique: Dutch roll",))


def test_SRS_HL_004_edit_makes_a_new_version_and_leaves_copies(
    library, hazards, program, new_point, content, fte
):
    point = new_point(technique_code="LEVEL")
    ftha = hazards.create(program.id, FthaInput(title="x", point_ids=(point,)), fte)
    hazard = library.add(content, fte)
    hazards.add_from_library(ftha, [hazard], fte)

    changed = content.model_copy(update={"causes": "Freezing rain", "systems": ("Engine",)})
    library.update(hazard, changed, fte)
    current = library.hazards()[-1]
    assert (current.version, current.causes, current.systems) == (2, "Freezing rain", ("Engine",))
    [copy] = hazards.get(ftha).hazards
    assert (copy.library_version, copy.content.causes) == (1, "Cloud")
    with pytest.raises(ValidationError, match="Nothing was changed"):
        library.update(hazard, changed, fte)


def test_SRS_HL_005_retired_hazard_stays_stored_but_is_not_suggested(
    library, hazards, program, new_point, content, fte
):
    point = new_point(technique_code="LEVEL")
    ftha = hazards.create(program.id, FthaInput(title="x", point_ids=(point,)), fte)
    hazard = library.add(content, fte)
    assert hazard in {item.hazard.id for item in hazards.suggestions(ftha)}
    library.retire(hazard, fte)
    assert hazard not in {item.hazard.id for item in hazards.suggestions(ftha)}
    assert hazard in {item.id for item in library.hazards(include_retired=True)}
    with pytest.raises(ValidationError, match="retired"):
        library.update(hazard, content, fte)
