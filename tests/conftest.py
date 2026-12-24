from types import SimpleNamespace

import pytest

from ftms.data.session import open_program_database
from ftms.domain.people import Actor, Role
from ftms.services.inputs import ConfigurationInput, ProgramInput
from ftms.services.overview import OverviewService
from ftms.services.programs import ProgramService
from ftms.services.requirements import RequirementService


@pytest.fixture
def sessions():
    """A temporary program database in memory."""
    return open_program_database()


@pytest.fixture
def programs(sessions):
    return ProgramService(sessions)


@pytest.fixture
def requirements(sessions):
    return RequirementService(sessions)


@pytest.fixture
def overview(sessions):
    return OverviewService(sessions)


@pytest.fixture
def engineer():
    return Actor("Dana Example", Role.DISCIPLINE_ENGINEER)


@pytest.fixture
def fte():
    return Actor("Sam Sample", Role.FTE)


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
