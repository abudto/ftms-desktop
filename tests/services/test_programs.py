from datetime import UTC, datetime, timedelta

import pytest

from ftms.data.program_models import ProgramRow
from ftms.domain.errors import ArchivedProgramError, ValidationError
from ftms.domain.risk import DEFAULT_RISK_MATRIX, Probability, RiskLevel, Severity
from ftms.domain.units import UnitSystem
from ftms.services import audit
from ftms.services.inputs import (
    ConfigurationInput,
    LimitsInput,
    ProgramInput,
    RequirementInput,
)


def test_SRS_PRG_001_program_is_stored_with_all_its_fields(programs, new_aircraft, fte):
    details = ProgramInput(
        name="Demo",
        aircraft_ids=(new_aircraft("SN 001"), new_aircraft("SN 002")),
        description="Synthetic",
        objectives="Show the app",
        unit_system=UnitSystem.IMPERIAL,
    )
    assert programs.get(programs.create(details, fte)).details == details


def test_program_names_are_unique(programs, program, fte):
    details = programs.get(program.id).details
    with pytest.raises(ValidationError, match="already exists"):
        programs.create(details, fte)
    programs.update(program.id, details, fte)  # keeping its own name is fine


def test_SRS_PRG_002_program_has_several_configurations(programs, program, fte):
    programs.add_configuration(program.id, ConfigurationInput(name="Landing"), fte)
    programs.update_configuration(
        program.configuration_id, ConfigurationInput(name="Cruise", description="Flaps 0"), fte
    )
    found = [(item.name, item.description) for item in programs.configurations(program.id)]
    assert found == [("Cruise", "Flaps 0"), ("Landing", "")]
    with pytest.raises(ValidationError, match="already exists"):
        programs.add_configuration(program.id, ConfigurationInput(name="Landing"), fte)


def test_SRS_PRG_003_limits_are_stored(programs, program, fte):
    assert programs.limits(program.id) == LimitsInput()
    limits = LimitsInput(
        vmo_kcas=340,
        mmo=0.82,
        max_alt_m=12000,
        min_weight_kg=15000,
        max_weight_kg=30000,
        cg_fwd_pct_mac=15,
        cg_aft_pct_mac=35,
        nz_min=-1,
        nz_max=2.5,
    )
    programs.set_limits(program.id, limits, fte)
    assert programs.limits(program.id) == limits


def test_SRS_PRG_004_archived_program_is_read_only(
    programs, requirements, program, ftr_values, fte
):
    content = RequirementInput(**ftr_values)
    ftr = requirements.submit(program.id, content, fte)
    programs.archive(program.id, fte)

    details = programs.get(program.id).details
    configuration = ConfigurationInput(name="Other")
    changes = [
        lambda: programs.update(program.id, details, fte),
        lambda: programs.archive(program.id, fte),
        lambda: programs.add_configuration(program.id, configuration, fte),
        lambda: programs.update_configuration(program.configuration_id, configuration, fte),
        lambda: programs.set_limits(program.id, LimitsInput(), fte),
        lambda: programs.set_risk_matrix(program.id, DEFAULT_RISK_MATRIX, fte),
        lambda: requirements.submit(program.id, content, fte),
        lambda: requirements.start_review(ftr, fte),
        lambda: requirements.accept(ftr, fte),
        lambda: requirements.return_to_requester(ftr, "Long enough reason", fte),
        lambda: requirements.resubmit(ftr, content, fte),
    ]
    for change in changes:
        with pytest.raises(ArchivedProgramError):
            change()
    assert programs.get(program.id).archived
    assert requirements.get(ftr).content == content


def test_SRS_HA_007_risk_matrix_can_be_changed_per_program(programs, program, fte):
    assert programs.risk_matrix(program.id) == DEFAULT_RISK_MATRIX
    changed = {**DEFAULT_RISK_MATRIX, (Severity.MINOR, Probability.REMOTE): RiskLevel.HIGH}
    programs.set_risk_matrix(program.id, changed, fte)
    assert programs.risk_matrix(program.id) == changed


def test_SRS_DATA_001_records_store_who_and_when(sessions, programs, program, fte, engineer):
    programs.update(program.id, programs.get(program.id).details, engineer)
    with sessions() as session:
        row = session.get_one(ProgramRow, program.id)
    assert (row.created_by, row.updated_by) == (fte.name, engineer.name)
    assert row.created_at < row.updated_at


def test_SRS_DATA_003_times_are_utc_and_labelled_z(sessions, programs, program):
    with sessions() as session:
        created_at = session.get_one(ProgramRow, program.id).created_at
    assert created_at.tzinfo is UTC
    assert abs(datetime.now(UTC) - created_at) < timedelta(minutes=1)
    assert audit.format_utc(datetime(2026, 1, 2, 3, 4, tzinfo=UTC)) == "2026-01-02 03:04Z"


def test_names_already_used_are_offered_again(programs, program, fte):
    assert programs.known_names() == [fte.name]
