from datetime import UTC, datetime

import pytest

from ftms.domain.errors import SafetyGateError, ValidationError
from ftms.domain.statuses import FlightStatus, PointResult, RequirementStatus, TestPointStatus
from ftms.services.inputs import FlightLogInput, PointLogInput, build

GOOD = PointLogInput(result=PointResult.GOOD)
REPEAT = PointLogInput(result=PointResult.REPEAT)


def at(hour, minute=0):
    return datetime(2026, 12, 28, hour, minute, tzinfo=UTC)


DETAILS = FlightLogInput(
    pilot="Pat Pilot",
    fte="Sam",
    takeoff_weight_kg=20000,
    fuel_kg=4000,
    takeoff_utc=at(9),
    landing_utc=at(11),
)


@pytest.fixture
def status(points, cards):
    return lambda card: points.get(cards.get(card).point.id).status


@pytest.fixture
def fly(logs, new_flight, fte):
    """Flies cards with the given results and closes the flight."""

    def run(number, results):
        flight = new_flight(number, results)
        logs.save_details(flight, DETAILS, fte)
        for card, content in results.items():
            logs.record(flight, card, content, fte)
        logs.close(flight, fte)
        return flight

    return run


def test_SRS_LOG_001_flight_details_are_saved(logs, new_flight, fte):
    flight = new_flight()
    logs.save_details(flight, DETAILS, fte)
    assert logs.get(flight).details == DETAILS
    with pytest.raises(ValidationError):
        build(FlightLogInput, **{**DETAILS.model_dump(), "landing_utc": at(8)})


@pytest.mark.parametrize(
    ("result", "expected"),
    [("Good", "Flown"), ("Repeat", "Ready"), ("Abort", "Ready"), ("No-test", "Ready")],
)
def test_SRS_LOG_003_result_moves_the_point(
    logs, new_flight, new_card, status, result, expected, fte
):
    card = new_card()
    flight = new_flight(card_ids=(card,))
    content = PointLogInput(result=result, pilot_comments="Smooth", anomalies="None")
    logs.record(flight, card, content, fte)
    assert status(card) == expected
    assert logs.get(flight).cards[0].log == content  # SRS-LOG-002


def test_SRS_LOG_003_result_can_be_corrected_before_closing(
    logs, flights, new_flight, new_card, status, fte
):
    card = new_card()
    flight = new_flight(card_ids=(card,))
    for content, expected in ((GOOD, "Flown"), (REPEAT, "Ready"), (GOOD, "Flown")):
        logs.record(flight, card, content, fte)
        assert status(card) == expected
    logs.record(flight, card, REPEAT, fte)
    other = new_flight("F002", (card,))
    with pytest.raises(ValidationError, match="scheduled on flight F002"):
        logs.record(flight, card, GOOD, fte)
    flights.remove_card(other, card, fte)
    logs.record(flight, card, GOOD, fte)
    with pytest.raises(ValidationError, match="logged result"):
        flights.remove_card(flight, card, fte)


def test_SRS_SEQ_003_result_needs_an_approved_analysis(
    logs, hazards, program, new_flight, new_card, fte
):
    card = new_card()
    flight = new_flight(card_ids=(card,))
    hazards.revise(hazards.find(program.id)[0].id, fte)
    with pytest.raises(SafetyGateError):
        logs.record(flight, card, GOOD, fte)


def test_SRS_LOG_005_closing_needs_a_complete_log_and_the_fte(
    logs, new_flight, new_card, engineer, fte
):
    card = new_card()
    flight = new_flight(card_ids=(card,))
    with pytest.raises(ValidationError) as error:
        logs.close(flight, fte)
    assert len(error.value.problems) == 2  # times and the result
    logs.save_details(flight, DETAILS, fte)
    logs.record(flight, card, GOOD, fte)
    with pytest.raises(ValidationError, match="Flight test engineer"):
        logs.close(flight, engineer)
    logs.close(flight, fte)
    assert logs.get(flight).closed_by == fte.name


def test_SRS_LOG_005_closed_log_only_takes_notes(logs, flights, fly, new_card, fte):
    card = new_card()
    flight = fly("F001", {card: GOOD})
    assert flights.get(flight).status is FlightStatus.CLOSED
    for action in (
        lambda: logs.record(flight, card, REPEAT, fte),
        lambda: logs.save_details(flight, DETAILS, fte),
        lambda: flights.remove_card(flight, card, fte),
        lambda: logs.close(flight, fte),
    ):
        with pytest.raises(ValidationError, match="is closed"):
            action()
    logs.add_entry(flight, at(12), "Data downloaded", fte)
    [entry] = logs.get(flight).entries
    assert (entry.text, entry.after_closing) == ("Data downloaded", True)


def test_SRS_LOG_004_free_text_entries_are_in_time_order(logs, new_flight, fte):
    flight = new_flight()
    logs.add_entry(flight, at(10), "Traffic nearby", fte)
    logs.add_entry(flight, at(9, 30), "Radio check", fte)
    entries = logs.get(flight).entries
    assert [(e.text, e.after_closing) for e in entries] == [
        ("Radio check", False),
        ("Traffic nearby", False),
    ]
    with pytest.raises(ValidationError):
        logs.add_entry(flight, at(10), "  ", fte)


def test_SRS_LOG_006_warns_when_time_on_condition_is_outside_the_flight(
    logs, new_flight, new_card, fte
):
    first, second = new_card(), new_card()
    flight = new_flight(card_ids=(first, second))
    logs.save_details(flight, DETAILS, fte)
    inside = GOOD.model_copy(
        update={"on_condition_start_utc": at(9), "on_condition_end_utc": at(11)}
    )
    logs.record(flight, first, inside, fte)
    outside = inside.model_copy(update={"on_condition_end_utc": at(11, 1)})
    logs.record(flight, second, outside, fte)
    [warning] = logs.get(flight).warnings
    assert warning.startswith("TC-002")


def test_SRS_TP_005_point_is_cleared_after_all_required_good_runs(logs, fly, new_card, status, fte):
    card = new_card(runs_required=2)
    fly("F001", {card: GOOD})
    assert status(card) is TestPointStatus.READY
    fly("F002", {card: REPEAT})
    assert status(card) is TestPointStatus.READY
    fly("F003", {card: GOOD})
    assert status(card) is TestPointStatus.CLEARED


def test_SRS_TP_005_point_returns_to_planned_without_an_approved_analysis(
    logs, hazards, program, new_flight, new_card, status, fte
):
    card = new_card(runs_required=2)
    flight = new_flight(card_ids=(card,))
    logs.save_details(flight, DETAILS, fte)
    logs.record(flight, card, GOOD, fte)
    hazards.revise(hazards.find(program.id)[0].id, fte)
    assert status(card) is TestPointStatus.FLOWN
    logs.close(flight, fte)
    assert status(card) is TestPointStatus.PLANNED


def test_SRS_FTR_006_requirement_is_satisfied_when_all_points_are_cleared(
    logs, requirements, fly, new_card, accepted, fte
):
    first, second = new_card(), new_card()
    flight = fly("F001", {first: GOOD, second: REPEAT})
    assert requirements.get(accepted).status is RequirementStatus.PLANNED
    assert logs.get(flight).requirement_changes == ()
    flight = fly("F002", {second: GOOD})
    assert requirements.get(accepted).status is RequirementStatus.SATISFIED
    [change] = logs.get(flight).requirement_changes
    assert change == "FTR-001: Level acceleration, Planned → Satisfied"


def test_logged_card_stays_as_it_was_flown(logs, cards, fly, new_card, fte):
    card = new_card()
    flight = fly("F001", {card: REPEAT})
    before = cards.get(card).content
    cards.update(card, before.model_copy(update={"procedure_steps": "New steps"}), fte)
    assert logs.get(flight).cards[0].card.content == before


def test_SRS_RPT_003_debrief_can_be_written_after_closing(logs, fly, new_card, fte):
    flight = fly("F001", {new_card(): GOOD})
    logs.set_debrief(flight, "All points flown as planned.", fte)
    assert logs.get(flight).debrief_summary == "All points flown as planned."
