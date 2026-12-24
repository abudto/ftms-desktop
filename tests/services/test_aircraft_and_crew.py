import pytest

from ftms.domain.errors import ValidationError
from ftms.domain.people import Affiliation, CrewFunction
from ftms.services.inputs import AircraftInput, CrewInput, FlightInput, build
from ftms.services.sample import load_sample


def test_SRS_AC_001_aircraft_are_stored_and_unique(services, new_aircraft, fte):
    first = new_aircraft("SN 001", serial_number="17", max_weight_kg=16000, notes="Synthetic")
    new_aircraft("SN 001", "DX-2")  # another type may have the same number
    [item, _] = services.aircraft.find()
    assert (item.id, item.name) == (first, "DX-1, SN 001")
    assert (item.content.serial_number, item.content.max_weight_kg) == ("17", 16000)
    with pytest.raises(ValidationError, match="already in the list"):
        new_aircraft("SN 001")
    with pytest.raises(ValidationError, match="Registration is required"):
        build(AircraftInput, aircraft_type="DX-1", registration=" ")


def test_SRS_AC_002_program_can_have_several_aircraft(
    services, programs, program, new_aircraft, new_flight, fte
):
    second = new_aircraft("SN 002")
    details = programs.get(program.id).details
    both = details.model_copy(update={"aircraft_ids": (program.aircraft_id, second)})
    programs.update(program.id, both, fte)
    names = [item.name for item in programs.get(program.id).aircraft]
    assert names == ["DX-1, SN 001", "DX-1, SN 002"]

    new_flight()  # with the first aircraft
    only_second = details.model_copy(update={"aircraft_ids": (second,)})
    with pytest.raises(ValidationError, match="SN 001 is used in flight F001"):
        programs.update(program.id, only_second, fte)
    programs.update(program.id, details, fte)
    assert len(programs.get(program.id).aircraft) == 1


def test_SRS_SEQ_001_flight_needs_an_aircraft_of_its_program(
    flights, program, new_aircraft, new_flight, fte
):
    flight = flights.get(new_flight())
    assert flight.aircraft.name == "DX-1, SN 001"
    foreign = new_aircraft("SN 009")
    values = {"flight_number": "F002", "planned_date": flight.planned_date}
    content = FlightInput(**values, aircraft_id=foreign, pilot="Pat", fte="Sam")
    with pytest.raises(ValidationError, match="aircraft of this program"):
        flights.create(program.id, content, fte)
    with pytest.raises(ValidationError, match="Aircraft is required"):
        build(FlightInput, **values, aircraft_id=None, pilot="Pat", fte="Sam")


def test_SRS_AC_003_flown_aircraft_keeps_its_identity(services, fte):
    load_sample(services)  # flight F001 with SN 001 is closed, F002 with SN 002 is not
    first, second = services.aircraft.find()
    renamed = first.content.model_copy(update={"registration": "SN 009"})
    with pytest.raises(ValidationError, match="closed flight"):
        services.aircraft.update(first.id, renamed, fte)
    services.aircraft.update(first.id, first.content.model_copy(update={"notes": "New"}), fte)
    services.aircraft.update(second.id, renamed, fte)
    assert [item.content.registration for item in services.aircraft.find()] == ["SN 001", "SN 009"]


def test_SRS_AC_004_retired_aircraft_is_not_offered(services, programs, program, fte):
    services.aircraft.set_active(program.aircraft_id, False, fte)
    assert services.aircraft.find() == []
    assert len(services.aircraft.find(include_retired=True)) == 1
    details = programs.get(program.id).details
    programs.update(program.id, details, fte)  # a program that uses it already keeps it
    with pytest.raises(ValidationError, match="aircraft list"):
        programs.create(details.model_copy(update={"name": "Other"}), fte)
    services.aircraft.set_active(program.aircraft_id, True, fte)
    assert len(services.aircraft.find()) == 1


def test_SRS_CREW_002_crew_members_are_stored_and_unique(services, fte):
    content = CrewInput(
        name="Pat Pilot",
        callsign="Echo",
        function=CrewFunction.PILOT,
        affiliation=Affiliation.AUTHORITY,
        notes="Synthetic",
    )
    member = services.crew.create(content, fte)
    [stored] = services.crew.find()
    assert (stored.id, stored.content) == (member, content)
    with pytest.raises(ValidationError, match="already in the crew list"):
        services.crew.create(content, fte)
    with pytest.raises(ValidationError) as error:
        build(CrewInput, name="", function=None)
    assert error.value.problems == ("Name is required.", "Function is required.")


def test_SRS_CREW_004_crew_changes_do_not_change_a_flight(services, flights, fte):
    program = load_sample(services)
    pat = next(item for item in services.crew.find() if item.content.name == "Pat Pilot")
    services.crew.update(pat.id, pat.content.model_copy(update={"name": "Pat Changed"}), fte)
    assert {flight.pilot for flight in flights.find(program)} == {"Pat Pilot"}


def test_SRS_CREW_005_retired_crew_is_not_offered(services, fte):
    load_sample(services)
    assert services.crew.names(CrewFunction.PILOT) == ["Chris Crew", "Pat Pilot"]
    assert services.crew.names(CrewFunction.FTE) == ["Sam Sample"]
    chris = services.crew.find()[0]
    services.crew.set_active(chris.id, False, fte)
    assert services.crew.names(CrewFunction.PILOT) == ["Pat Pilot"]
    services.crew.set_active(chris.id, True, fte)
    assert len(services.crew.names(CrewFunction.PILOT)) == 2
