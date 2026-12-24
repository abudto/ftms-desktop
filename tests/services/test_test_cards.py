import pytest

from ftms.domain.errors import ValidationError
from ftms.domain.risk import RiskLevel
from ftms.services.inputs import CardInput, LimitsInput

CONTENT = CardInput(procedure_steps="Trim\nDecelerate", abort_criteria="Any wing drop")


def test_SRS_CARD_001_card_is_prefilled_from_its_point(cards, programs, program, new_point, fte):
    limits = LimitsInput(vmo_kcas=340, mmo=0.82, max_alt_m=12000, nz_max=2.5)
    programs.set_limits(program.id, limits, fte)
    point = new_point(alt_m=4000, data_requirements="Airspeed, angle of attack")
    values = cards.prefill(point)
    assert values["data_to_record"] == "Airspeed, angle of attack"
    assert values["limits"].splitlines() == [
        "Vmo 340 KCAS",
        "Mmo Mach 0.82",
        "Maximum altitude 12,000 m",
        "Maximum load factor 2.5 g",
    ]
    card = cards.get(cards.create(point, CONTENT, fte))
    assert card.point.content.alt_m == 4000
    assert card.point.requirement_numbers == ("FTR-001",)


def test_SRS_CARD_002_card_number_and_analysis(cards, program, new_point, approve, fte):
    first, second = new_point(), new_point()
    approve(second, risk="Medium")
    cards.create(first, CONTENT, fte)
    cards.create(second, CONTENT, fte)
    found = cards.find(program.id)
    assert [card.number for card in found] == ["TC-001", "TC-002"]
    assert (found[1].ftha_label, found[1].risk) == ("THA-001 rev 0", RiskLevel.MEDIUM)
    assert found[1].ftha_text == "THA-001 rev 0, risk Medium"
    with pytest.raises(ValidationError, match="already has a test card"):
        cards.create(first, CONTENT, fte)


def test_SRS_CARD_005_card_before_approval(cards, hazards, new_point, approve, fte):
    point = new_point()
    card = cards.create(point, CONTENT, fte)
    assert not cards.get(card).approved
    assert cards.get(card).ftha_text.startswith("FTHA not approved")
    ftha = approve(point)
    assert cards.get(card).approved
    hazards.revise(ftha, fte)
    assert cards.get(card).ftha_text == "FTHA not approved (THA-001 rev 1)"


def test_card_can_change_until_it_is_flown(cards, points, new_point, set_status, fte):
    point = new_point()
    card = cards.create(point, CONTENT, fte)
    changed = CONTENT.model_copy(update={"tolerances": "Speed 3 KCAS"})
    cards.update(card, changed, fte)
    assert cards.get(card).content == changed
    with pytest.raises(ValidationError, match="has test card TC-001"):
        points.delete(point, fte)
    set_status(point, "Flown")
    with pytest.raises(ValidationError, match="has been flown"):
        cards.update(card, CONTENT, fte)


def test_SRS_DATA_005_unused_card_can_be_deleted(cards, program, new_point, fte):
    point = new_point()
    cards.delete(cards.create(point, CONTENT, fte), fte)
    assert cards.find(program.id) == []
    assert [item.id for item in cards.points_without_card(program.id)] == [point]
