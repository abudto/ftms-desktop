from datetime import date
from types import SimpleNamespace

import pytest

from ftms.data.program_models import FthaRow, PointRow
from ftms.data.session import open_library_database, open_program_database
from ftms.domain.people import Actor, Role
from ftms.domain.risk import Probability, Severity
from ftms.services.container import create_services
from ftms.services.inputs import (
    CardInput,
    ConfigurationInput,
    FlightInput,
    FthaInput,
    HazardInput,
    PointInput,
    ProgramInput,
    RequirementInput,
)


@pytest.fixture
def sessions():
    """A temporary program database in memory."""
    return open_program_database()


@pytest.fixture
def services(sessions):
    return create_services(sessions, open_library_database())


@pytest.fixture
def programs(services):
    return services.programs


@pytest.fixture
def requirements(services):
    return services.requirements


@pytest.fixture
def points(services):
    return services.points


@pytest.fixture
def hazards(services):
    return services.hazards


@pytest.fixture
def library(services):
    return services.library


@pytest.fixture
def cards(services):
    return services.cards


@pytest.fixture
def flights(services):
    return services.flights


@pytest.fixture
def logs(services):
    return services.logs


@pytest.fixture
def overview(services):
    return services.overview


@pytest.fixture
def engineer():
    return Actor("Dana Example", Role.DISCIPLINE_ENGINEER)


@pytest.fixture
def fte():
    return Actor("Sam Sample", Role.FTE)


@pytest.fixture
def approver():
    return Actor("Alex Approver", Role.APPROVER)


@pytest.fixture
def program(programs, fte):
    """A synthetic program with one configuration."""
    details = ProgramInput(name="Demo program", aircraft_type="DX-1", aircraft_serial="SN 001")
    program_id = programs.create(details, fte)
    configuration_id = programs.add_configuration(program_id, ConfigurationInput(name="Clean"), fte)
    return SimpleNamespace(id=program_id, configuration_id=configuration_id)


@pytest.fixture
def ftr_required():
    """The values every requirement needs."""
    return {
        "title": "Level acceleration",
        "discipline": "Performance",
        "requester": "Dana Example",
        "objective": "Measure specific excess power",
        "parameters": "Airspeed, altitude, fuel flow",
        "success_criteria": "Steady data over the speed range",
        "priority": "High",
    }


@pytest.fixture
def ftr_values(program, ftr_required):
    """A requirement with every test condition, in SI units."""
    return {
        **ftr_required,
        "alt_min_m": 3000,
        "alt_max_m": 6000,
        "speed_type": "KCAS",
        "speed_min": 180,
        "speed_max": 300,
        "weight_kg": 20000,
        "cg_pct_mac": 25,
        "configuration_id": program.configuration_id,
    }


@pytest.fixture
def accepted(requirements, program, ftr_values, fte):
    """The ID of an accepted requirement."""
    ftr = requirements.submit(program.id, RequirementInput(**ftr_values), fte)
    requirements.start_review(ftr, fte)
    requirements.accept(ftr, fte)
    return ftr


@pytest.fixture
def set_status(sessions):
    """Puts a test point in a status that no screen can reach yet."""

    def change(point_id, status):
        with sessions.begin() as session:
            session.get_one(PointRow, point_id).status = status

    return change


@pytest.fixture
def new_point(points, program, accepted, fte):
    """Creates a test point, a stall unless told otherwise, and returns its ID."""

    def create(**values):
        base = {"requirement_ids": (accepted,), "technique_code": "STALL", "title": "Stall"}
        [point] = points.create(program.id, [PointInput(**{**base, **values})], fte)
        return point

    return create


@pytest.fixture
def approve(hazards, program, fte, approver):
    """Covers points with an approved analysis of the given risk, and returns its ID."""

    def create(*point_ids, risk="Low"):
        after = {"Low": Severity.MINOR, "Medium": Severity.HAZARDOUS, "High": Severity.CATASTROPHIC}
        ftha = hazards.create(program.id, FthaInput(title="Analysis", point_ids=point_ids), fte)
        hazard = HazardInput(
            description="Hazard",
            mitigations="Mitigation",
            severity_before=Severity.CATASTROPHIC,
            probability_before=Probability.REMOTE,
            severity_after=after[risk],
            probability_after=Probability.REMOTE,
        )
        hazards.add_hazard(ftha, hazard, fte)
        hazards.submit(ftha, fte)
        hazards.approve(ftha, approver)
        return ftha

    return create


@pytest.fixture
def new_card(cards, new_point, approve, fte):
    """Creates a card for a new point with an approved analysis, and returns its ID."""

    def create(risk="Low", **values):
        point = new_point(**values)
        approve(point, risk=risk)
        content = CardInput(procedure_steps="Trim\nDecelerate", abort_criteria="Any wing drop")
        return cards.create(point, content, fte)

    return create


@pytest.fixture
def new_flight(flights, program, fte):
    def create(number="F001", card_ids=()):
        content = FlightInput(
            flight_number=number, planned_date=date(2026, 12, 28), pilot="Pat Pilot", fte="Sam"
        )
        flight = flights.create(program.id, content, fte)
        for card in card_ids:
            flights.add_card(flight, card, fte)
        return flight

    return create


@pytest.fixture
def set_ftha(sessions):
    """Puts an analysis in a status without its side effects, to test the gate alone."""

    def change(ftha_id, status):
        with sessions.begin() as session:
            session.get_one(FthaRow, ftha_id).status = status

    return change
