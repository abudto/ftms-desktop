"""A sample program with synthetic data that covers the whole workflow (SRS-DAT-001, -002).

The aircraft, the people and all values are invented.
"""

from datetime import UTC, date, datetime
from typing import Any

from ftms.domain.errors import ValidationError
from ftms.domain.people import Actor, Affiliation, CrewFunction, Role
from ftms.domain.risk import Probability, Severity
from ftms.domain.statuses import PointResult
from ftms.domain.units import Quantity, UnitSystem, to_si
from ftms.services.container import Services
from ftms.services.inputs import (
    AircraftInput,
    CardInput,
    ConfigurationInput,
    CrewInput,
    FlightInput,
    FlightLogInput,
    FthaInput,
    LimitsInput,
    PointInput,
    PointLogInput,
    ProgramInput,
    RequirementInput,
    build,
)
from ftms.services.test_points import grid

NAME = "Sample program (synthetic)"
_ENGINEER = Actor("Dana Example", Role.DISCIPLINE_ENGINEER)
_FTE = Actor("Sam Sample", Role.FTE)
_APPROVER = Actor("Alex Approver", Role.APPROVER)


def _ft(value: float) -> float:
    return to_si(value, Quantity.ALTITUDE, UnitSystem.IMPERIAL)


def _lb(value: float) -> float:
    return to_si(value, Quantity.WEIGHT, UnitSystem.IMPERIAL)


def load_sample(services: Services) -> int:
    """Create the sample program and return its ID."""
    if any(program.details.name == NAME for program in services.programs.all()):
        raise ValidationError("The sample program is loaded already.")
    aircraft = [_aircraft(services, registration) for registration in ("SN 001", "SN 002")]
    _crew(services)
    program = services.programs.create(
        ProgramInput(
            name=NAME,
            aircraft_ids=tuple(aircraft),
            description="Invented twin-engine business jet.",
            objectives="Show every step from requirement to post-flight report.",
            unit_system=UnitSystem.IMPERIAL,
        ),
        _FTE,
    )
    services.programs.set_limits(
        program,
        LimitsInput(
            vmo_kcas=340,
            mmo=0.82,
            max_alt_m=_ft(41_000),
            min_weight_kg=_lb(20_000),
            max_weight_kg=_lb(36_000),
            cg_fwd_pct_mac=16,
            cg_aft_pct_mac=36,
            nz_min=-1,
            nz_max=2.5,
            stall_speed_kcas=105,
        ),
        _FTE,
    )
    cruise, landing = (
        services.programs.add_configuration(
            program, ConfigurationInput(name=name, description=text), _FTE
        )
        for name, text in (("Cruise", "Gear up, flaps 0"), ("Landing", "Gear down, flaps full"))
    )
    performance, stall, radio = _requirements(services, program, cruise, landing)

    level = PointInput(
        requirement_ids=(performance,),
        technique_code="ACCEL",
        title="Level acceleration, cruise",
        weight_kg=_lb(32_000),
        cg_pct_mac=25,
        configuration_id=cruise,
        data_requirements="Airspeed, altitude, fuel flow, load factor",
    )
    accelerations = services.points.create(
        program, grid(level, [_ft(10_000), _ft(20_000), _ft(30_000)], [250]), _FTE
    )
    stalls = services.points.create(
        program,
        [
            _stall(stall, "Stall, cruise, forward CG", 125, 18, cruise),
            _stall(stall, "Stall, landing, aft CG", 110, 34, landing),
        ],
        _FTE,
    )
    checks = services.points.create(
        program,
        [
            PointInput(
                requirement_ids=(radio,),
                technique_code="SYS",
                title="Radio check in flight",
                data_requirements="Audio recording",
            )
        ],
        _FTE,
    )

    _analysis(services, program, "Level accelerations", accelerations, approve=True)
    _analysis(services, program, "System checks", checks, approve=True)
    # Stays in Draft, so the safety gate can be shown with the stall cards.
    _analysis(services, program, "Stalls", stalls, approve=False)

    cards = {point: _card(services, point) for point in (*accelerations, *stalls, *checks)}
    services.flights.set_prerequisites(accelerations[1], [accelerations[0]], _FTE)
    services.flights.set_prerequisites(accelerations[2], [accelerations[1]], _FTE)

    first = _flight(services, program, "F001", date(2026, 12, 21), aircraft[0], cruise)
    for point in (*checks, accelerations[0], accelerations[1]):
        services.flights.add_card(first, cards[point], _FTE)
    _log_first_flight(services, first, cruise, [cards[p] for p in (*checks, *accelerations[:2])])

    second = _flight(services, program, "F002", date(2026, 12, 29), aircraft[1], cruise)
    for point in accelerations[1:]:
        services.flights.add_card(second, cards[point], _FTE)
    return program


def _aircraft(services: Services, registration: str) -> int:
    """The aircraft with this registration. It may be in the list already."""
    content = AircraftInput(
        aircraft_type="DX-1 demonstrator",
        registration=registration,
        max_weight_kg=_lb(36_000),
        fuel_capacity_kg=_lb(12_000),
        notes="Invented aircraft of the sample program.",
    )
    for item in services.aircraft.find(include_retired=True):
        if item.name == f"{content.aircraft_type}, {registration}":
            services.aircraft.set_active(item.id, True, _FTE)
            return item.id
    return services.aircraft.create(content, _FTE)


def _crew(services: Services) -> None:
    known = {member.content.name for member in services.crew.find(include_retired=True)}
    for name, function in (
        ("Pat Pilot", CrewFunction.PILOT),
        ("Chris Crew", CrewFunction.PILOT),
        (_FTE.name, CrewFunction.FTE),
    ):
        if name not in known:
            content = CrewInput(name=name, function=function, affiliation=Affiliation.COMPANY)
            services.crew.create(content, _FTE)


def _requirements(
    services: Services, program: int, cruise: int, landing: int
) -> tuple[int, int, int]:
    def submit(**values: Any) -> int:
        content = build(RequirementInput, **{"requester": _ENGINEER.name, **values})
        return services.requirements.submit(program, content, _ENGINEER)

    performance = submit(
        title="Specific excess power in cruise",
        discipline="Performance",
        objective="Measure specific excess power at three altitudes",
        parameters="Airspeed, altitude, fuel flow, load factor",
        alt_min_m=_ft(10_000),
        alt_max_m=_ft(30_000),
        speed_min=200,
        speed_max=300,
        weight_kg=_lb(32_000),
        cg_pct_mac=25,
        configuration_id=cruise,
        success_criteria="Steady data over the whole speed range",
        priority="High",
        cert_reference="CS 25.101",
    )
    stall = submit(
        title="Stall speeds",
        discipline="Aerodynamics",
        objective="Find the stall speeds in cruise and landing configuration",
        parameters="Airspeed, angle of attack, normal load factor",
        alt_min_m=_ft(15_000),
        alt_max_m=_ft(20_000),
        configuration_id=landing,
        success_criteria="Clear stall identification in each run",
        priority="High",
        cert_reference="CS 25.103",
    )
    radio = submit(
        title="Radio function in flight",
        discipline="Systems",
        objective="Check both radios in flight",
        parameters="Audio quality",
        success_criteria="Clear audio on both radios",
        priority="Medium",
    )
    for requirement in (performance, stall, radio):
        services.requirements.start_review(requirement, _FTE)
        services.requirements.accept(requirement, _FTE)
    returned = submit(
        title="High speed handling",
        discipline="Aerodynamics",
        objective="Check handling near the speed limit",
        parameters="Control forces, load factor",
        success_criteria="No unusual behaviour",
        priority="Low",
    )
    services.requirements.start_review(returned, _FTE)
    services.requirements.return_to_requester(
        returned, "Please give the altitude and speed range.", _FTE
    )
    submit(
        title="Takeoff distance",
        discipline="Performance",
        objective="Measure takeoff distance",
        parameters="Position, airspeed, wind",
        success_criteria="Three runs within the wind limits",
        priority="Medium",
    )
    return performance, stall, radio


def _stall(requirement: int, title: str, speed: float, cg: float, configuration: int) -> PointInput:
    return PointInput(
        requirement_ids=(requirement,),
        technique_code="STALL",
        title=title,
        alt_m=_ft(18_000),
        speed=speed,
        weight_kg=_lb(30_000),
        cg_pct_mac=cg,
        configuration_id=configuration,
        runs_required=2,
        data_requirements="Airspeed, angle of attack, normal load factor",
    )


def _analysis(
    services: Services, program: int, title: str, points: list[int], *, approve: bool
) -> None:
    content = FthaInput(title=title, point_ids=tuple(points))
    ftha = services.hazards.create(program, content, _FTE)
    suggested = [item.hazard.id for item in services.hazards.suggestions(ftha)][:3]
    services.hazards.add_from_library(ftha, suggested, _FTE)
    for hazard in services.hazards.get(ftha).hazards:
        before = hazard.content
        assert before.severity_before is not None
        # The mitigations make each hazard less likely, not less severe.
        rated = before.model_copy(
            update={
                "severity_after": Severity(before.severity_before),
                "probability_after": Probability.EXTREMELY_IMPROBABLE,
            }
        )
        services.hazards.update_hazard(hazard.id, rated, _FTE)
    if approve:
        services.hazards.submit(ftha, _FTE)
        services.hazards.approve(ftha, _APPROVER)


_PROCEDURES = {
    "ACCEL": (
        "Trim in level flight below the start speed\nSet the briefed thrust\n"
        "Accelerate at constant altitude to the end speed\nReduce thrust and recover",
        "Altitude more than 300 ft off target\nAny unusual vibration\nSpeed above 330 KCAS",
    ),
    "STALL": (
        "Trim at the target speed\nReduce speed by 1 KCAS per second\n"
        "Recover at the first stall cue\nRecord the speed at the cue",
        "Wing drop of more than 20 degrees\nAltitude below 15,000 ft",
    ),
    "SYS": (
        "Tune radio 1 to the test frequency\nTransmit and note the reply\nRepeat with radio 2",
        "Loss of contact with air traffic control",
    ),
}


def _card(services: Services, point: int) -> int:
    steps, abort = _PROCEDURES[services.points.get(point).content.technique_code]
    filled = services.cards.prefill(point)
    content = CardInput(
        tolerances="Altitude ±200 ft, speed ±5 KCAS",
        abort_criteria=abort,
        **{**filled, "procedure_steps": steps},
    )
    return services.cards.create(point, content, _FTE)


def _flight(
    services: Services, program: int, number: str, day: date, aircraft: int, configuration: int
) -> int:
    content = FlightInput(
        flight_number=number,
        planned_date=day,
        aircraft_id=aircraft,
        configuration_id=configuration,
        pilot="Pat Pilot",
        copilot="Chris Crew",
        fte=_FTE.name,
    )
    return services.flights.create(program, content, _FTE)


def _log_first_flight(
    services: Services, flight: int, configuration: int, cards: list[int]
) -> None:
    def at(hour: int, minute: int) -> datetime:
        return datetime(2026, 12, 21, hour, minute, tzinfo=UTC)

    details = FlightLogInput(
        configuration_id=configuration,
        pilot="Pat Pilot",
        copilot="Chris Crew",
        fte=_FTE.name,
        takeoff_weight_kg=_lb(33_500),
        fuel_kg=_lb(9_000),
        takeoff_utc=at(9, 5),
        landing_utc=at(10, 50),
    )
    services.logs.save_details(flight, details, _FTE)
    services.logs.add_entry(flight, at(9, 40), "Light turbulence below 12,000 ft", _FTE)
    results = [
        PointLogInput(
            result=PointResult.GOOD,
            on_condition_start_utc=at(9, 15),
            on_condition_end_utc=at(9, 20),
            pilot_comments="Both radios clear.",
        ),
        PointLogInput(
            result=PointResult.GOOD,
            on_condition_start_utc=at(9, 45),
            on_condition_end_utc=at(9, 52),
            pilot_comments="Steady run.",
            fte_comments="Good data over the whole range.",
        ),
        PointLogInput(
            result=PointResult.REPEAT,
            on_condition_start_utc=at(10, 10),
            on_condition_end_utc=at(10, 14),
            fte_comments="Altitude drifted out of tolerance.",
            anomalies="Fuel flow reading on engine 2 dropped out for 3 seconds.",
        ),
    ]
    for card, result in zip(cards, results, strict=True):
        services.logs.record(flight, card, result, _FTE)
    services.logs.set_debrief(
        flight,
        "Two of three points are good. The run at 20,000 ft must be repeated. "
        "Instrumentation checks the fuel flow signal before the next flight.",
        _FTE,
    )
    services.logs.close(flight, _FTE)
