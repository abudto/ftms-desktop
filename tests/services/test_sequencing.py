from datetime import date

import pytest

from ftms.domain.errors import SafetyGateError, ValidationError
from ftms.domain.statuses import TestPointStatus
from ftms.services.inputs import CardInput, FlightInput

CARD = CardInput(procedure_steps="Trim", abort_criteria="Any wing drop")


def numbers(flight):
    return [item.card.number for item in flight.items]


def test_SRS_SEQ_001_flight_is_created_with_its_crew(flights, program, new_flight, fte):
    flight = flights.get(new_flight())
    assert (flight.number, flight.pilot, flight.status) == ("F001", "Pat Pilot", "Planned")
    with pytest.raises(ValidationError, match="already exists"):
        new_flight()
    changed = FlightInput(
        flight_number="F001",
        planned_date=date(2026, 12, 29),
        aircraft_id=program.aircraft_id,
        configuration_id=program.configuration_id,
        pilot="Pat Pilot",
        copilot="Chris",
        fte="Sam",
    )
    flights.update(flight.id, changed, fte)
    flight = flights.get(flight.id)
    assert (flight.copilot, flight.configuration_name) == ("Chris", "Clean")


def test_SRS_SEQ_002_cards_are_added_ordered_and_removed(
    flights, cards, points, new_flight, new_card, fte
):
    first, second, third = new_card(), new_card(), new_card()
    flight = new_flight(card_ids=(first, second, third))
    point = cards.get(first).point.id
    assert points.get(point).status is TestPointStatus.SCHEDULED
    flights.reorder(flight, [third, first, second], fte)
    assert numbers(flights.get(flight)) == ["TC-003", "TC-001", "TC-002"]
    flights.remove_card(flight, first, fte)
    assert numbers(flights.get(flight)) == ["TC-003", "TC-002"]
    assert points.get(point).status is TestPointStatus.READY
    with pytest.raises(ValidationError, match="has changed"):
        flights.reorder(flight, [first, second, third], fte)


def test_SRS_SEQ_002_a_point_is_in_one_open_sequence(flights, new_flight, new_card, fte):
    card = new_card()
    new_flight(card_ids=(card,))
    other = new_flight("F002")
    with pytest.raises(ValidationError, match="Scheduled on flight F001"):
        flights.add_card(other, card, fte)


@pytest.mark.parametrize("state", ["none", "Draft", "Submitted", "Rejected", "Approved", "revised"])
def test_SRS_SEQ_003_gate_blocks_unapproved_ftha(
    flights, cards, hazards, points, new_flight, new_point, approve, set_ftha, state, fte
):
    point = new_point()
    card = cards.create(point, CARD, fte)
    flight = new_flight()
    if state != "none":
        ftha = approve(point)
        if state == "revised":
            hazards.revise(ftha, fte)
        else:
            set_ftha(ftha, state)
    if state == "Approved":
        flights.add_card(flight, card, fte)
        assert numbers(flights.get(flight)) == ["TC-001"]
        return
    reason = {"none": "not covered", "revised": "THA-001 rev 1, which is Draft"}
    # The point is Ready in the first cases, so only the gate itself can stop the card.
    with pytest.raises(SafetyGateError, match=reason.get(state, f"which is {state}")):
        flights.add_card(flight, card, fte)
    assert flights.get(flight).items == ()


def test_SRS_SEQ_003_gate_holds_without_a_technique(
    flights, cards, new_flight, new_point, approve, fte
):
    point = new_point(technique_code="")
    card, flight = cards.create(point, CARD, fte), new_flight()
    with pytest.raises(SafetyGateError, match="not covered"):
        flights.add_card(flight, card, fte)
    approve(point)
    flights.add_card(flight, card, fte)
    assert numbers(flights.get(flight)) == ["TC-001"]


def test_SRS_SEQ_009_document_is_refused_after_a_revision(
    flights, hazards, points, cards, new_flight, new_card, approver, fte
):
    card = new_card()
    flight = new_flight(card_ids=(card,))
    assert flights.for_document(flight).number == "F001"
    ftha = hazards.revise(hazards.find(1)[0].id, fte)
    with pytest.raises(SafetyGateError, match="rev 1"):
        flights.for_document(flight)
    assert "rev 1" in flights.get(flight).items[0].blocked

    # Approved again: the card is still in the sequence, so its point is Scheduled again.
    hazards.submit(ftha, fte)
    hazards.approve(ftha, approver)
    assert flights.for_document(flight).items[0].blocked is None
    assert points.get(cards.get(card).point.id).status is TestPointStatus.SCHEDULED


def test_SRS_SEQ_010_empty_sequence_has_no_document(flights, new_flight):
    with pytest.raises(ValidationError, match="empty"):
        flights.for_document(new_flight())


def test_SRS_SEQ_004_prerequisites_cannot_go_in_circles(flights, new_point, fte):
    a, b, c = new_point(), new_point(), new_point()
    flights.set_prerequisites(b, [a], fte)
    flights.set_prerequisites(c, [b], fte)
    assert [point.id for point in flights.prerequisites(c)] == [b]
    for required in (a, c):
        with pytest.raises(ValidationError, match="depends on"):
            flights.set_prerequisites(a, [required], fte)
    flights.set_prerequisites(c, [], fte)
    assert flights.prerequisites(c) == []


def test_SRS_SEQ_005_warns_when_a_prerequisite_is_not_met(
    flights, cards, new_flight, new_card, set_status, fte
):
    first, second = new_card(), new_card()
    needed = cards.get(first).point.id
    flights.set_prerequisites(cards.get(second).point.id, [needed], fte)
    flight = new_flight(card_ids=(second, first))
    [warning] = flights.get(flight).warnings
    assert "FTR-001-02 needs FTR-001-01 first" in warning
    flights.reorder(flight, [first, second], fte)
    assert flights.get(flight).warnings == ()
    flights.remove_card(flight, first, fte)
    assert len(flights.get(flight).warnings) == 1
    set_status(needed, "Cleared")
    assert flights.get(flight).warnings == ()


def test_SRS_SEQ_006_buildup_warning_must_be_acknowledged(flights, new_flight, new_card, fte):
    low, medium, third = new_card("Low"), new_card("Medium"), new_card("Low")
    flight = new_flight(card_ids=(medium, low))
    assert flights.get(flight).buildup_warnings == (
        "TC-001 (risk Low) comes after TC-002 (risk Medium).",
    )
    with pytest.raises(ValidationError, match="Acknowledge"):
        flights.for_document(flight)
    flights.acknowledge_buildup(flight, fte)
    assert flights.for_document(flight).buildup_acknowledged_by == fte.name

    flights.add_card(flight, third, fte)  # another sequence, so it has to be looked at again
    assert flights.get(flight).needs_acknowledgement
    flights.reorder(flight, [low, third, medium], fte)
    assert flights.get(flight).buildup_warnings == ()


def test_SRS_SEQ_007_warns_for_high_risk(flights, new_flight, new_card):
    flight = new_flight(card_ids=(new_card("Low"), new_card("High")))
    assert flights.get(flight).warnings == ("TC-002 is High risk (THA-002 rev 0).",)
