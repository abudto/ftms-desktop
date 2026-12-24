from datetime import date
from types import SimpleNamespace

import pytest
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

from ftms.data.program_models import FthaRow, PointRow
from ftms.data.session import open_crew_database, open_library_database, open_program_database
from ftms.domain.people import Actor, Role
from ftms.domain.risk import Probability, Severity
from ftms.services.container import create_services
from ftms.services.inputs import (
    AircraftInput,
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
    return create_services(sessions, open_library_database(), open_crew_database())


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
def new_aircraft(services, fte):
    def create(registration="SN 001", aircraft_type="DX-1", **values):
        content = AircraftInput(aircraft_type=aircraft_type, registration=registration, **values)
        return services.aircraft.create(content, fte)

    return create


@pytest.fixture
def other_program(programs, new_aircraft, fte):
    """The ID of a second program, with its own aircraft."""
    aircraft = new_aircraft("SN 002", "DX-2")
    return programs.create(ProgramInput(name="Other", aircraft_ids=(aircraft,)), fte)


@pytest.fixture
def program(programs, new_aircraft, fte):
    """A synthetic program with one aircraft and one configuration."""
    aircraft_id = new_aircraft()
    details = ProgramInput(name="Demo program", aircraft_ids=(aircraft_id,))
    program_id = programs.create(details, fte)
    configuration_id = programs.add_configuration(program_id, ConfigurationInput(name="Clean"), fte)
    return SimpleNamespace(
        id=program_id, configuration_id=configuration_id, aircraft_id=aircraft_id
    )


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
            flight_number=number,
            planned_date=date(2026, 12, 28),
            aircraft_id=program.aircraft_id,
            pilot="Pat Pilot",
            fte="Sam",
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


STALL_ROWS = (
    ("Condition ID", "Configuration", "Weight & CG", "Entry Rate"),
    ("STL-01", "Clean — V<sub>S1</sub>", "MTOW &amp; Light Wt / Fwd CG", "3 points at 1 kt/sec"),
    ("STL-02", "Landing — V<sub>S0</sub>", "MLW / Aft CG", "1 kt/sec"),
)
CLIMB_ROWS = (
    ("Condition ID", "Flight Segment", "Power", "Altitude & Speed"),
    ("CLB-01", "Saw-tooth climb", "MCL", "5,000 / 15,000 ft; 5 speeds from V<sub>X</sub>"),
    ("CLB-02", "Second segment", "MTO", "100 ft AGL; at 120, 140 KIAS"),
    ("CLB-03", "Drift down", "MCT", "8,000 ft; V<sub>YSE</sub>, and V<sub>YSE</sub> + 10 kt"),
)


@pytest.fixture
def requirement_pdf(tmp_path):
    """Writes a synthetic PDF in the engineering team's layout (SDD 7.6)."""

    def write(name="requirements.pdf", document="FTR-DEMO-01 (Rev A)", climb=CLIMB_ROWS):
        styles = getSampleStyleSheet()

        def table(rows):
            cells = [[Paragraph(text, styles["BodyText"]) for text in row] for row in rows]
            grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "black")])
            return Table(cells, style=grid, repeatRows=1)

        def heading(text):
            return Paragraph(f"<b>{text}</b>", styles["BodyText"])

        def requirement(reference, number, title, rows):
            texts = {
                "Purpose & Engineering Objective": ["Find the reference speed V<sub>SR</sub>."],
                "Related Regulations": ["• CS 1.1"],
                "Required Equipment & Instrumentation (FTI)": ["• Air data: Nose boom."],
                "Test Conditions Matrix": rows,
                "Test Procedure": ["1. Trim at 1.3 V<sub>S</sub>. " + "Hold it. " * 20, "2. Slow."],
                "Data Recording & Pre-Test Prerequisites": [
                    "• Sampling Rate: 20 Hz.",
                    "• Prerequisites: Scales checked.",
                ],
                "Pass / Fail Criteria": ["• Pass: Within 1.5 kt.", "• Fail: More."],
            }
            yield heading(f"{reference} • DEMO")
            yield heading(f"{number}. {title}")
            for index, (name, content) in enumerate(texts.items(), start=1):
                yield heading(f"{number}.{index} {name}")
                if content is rows:
                    yield table(rows)
                else:
                    yield from (Paragraph(text, styles["BodyText"]) for text in content)
            yield PageBreak()

        cover = (("Document ID", document), ("Originating Team", "Flight Performance"))
        index = (
            ("FTR ID", "Test Title", "Primary Regulation", "TC Dependency"),
            ("FTR-DEMO-001", "Stall speeds", "CS 1.2", "None"),
            ("FTR-DEMO-002", "Climb", "CS 1.3", "Requires FTR-001"),
        )
        story = [
            table(cover),
            Paragraph("Note", styles["BodyText"]),
            table(index),
            PageBreak(),
            *requirement("FTR-DEMO-001", 1, "Stall Speed Determination", STALL_ROWS),
            *requirement("FTR-DEMO-002", 2, "Steady Climb Gradient", climb),
        ]
        path = tmp_path / name
        SimpleDocTemplate(str(path)).build(story)
        return path

    return write
