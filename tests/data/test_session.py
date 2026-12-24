import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ftms.data import session as session_module
from ftms.data.crew_models import CrewBase
from ftms.data.library_models import LibraryBase
from ftms.data.program_models import Base, ConfigurationRow
from ftms.data.session import open_crew_database, open_library_database, open_program_database
from ftms.services import audit
from ftms.services.aircraft import AircraftService
from ftms.services.container import create_services
from ftms.services.inputs import AircraftInput, ProgramInput
from ftms.services.programs import ProgramService
from ftms.services.sequencing import SequenceService


@pytest.mark.parametrize(
    ("open_database", "base"),
    [
        (open_program_database, Base),
        (open_library_database, LibraryBase),
        (open_crew_database, CrewBase),
    ],
)
def test_migrations_create_exactly_the_tables_in_the_models(open_database, base):
    with open_database()() as session:
        migration = MigrationContext.configure(session.connection())
        assert compare_metadata(migration, base.metadata) == []


def test_data_is_still_there_after_reopening_the_file(tmp_path, fte):
    path = tmp_path / "100% demo" / "ftms.db"
    path.parent.mkdir()
    sessions = open_program_database(path)
    content = AircraftInput(aircraft_type="DX-1", registration="SN 001")
    aircraft = AircraftService(sessions).create(content, fte)
    details = ProgramInput(name="Demo", aircraft_ids=(aircraft,))
    ProgramService(sessions).create(details, fte)

    [program] = ProgramService(open_program_database(path)).all()
    assert program.details == details


def test_foreign_keys_are_enforced(sessions, fte):
    row = ConfigurationRow(program_id=999, name="X", description="", **audit.created(fte))
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(row)


def test_upgrade_keeps_requirements_saved_by_the_first_version(tmp_path, monkeypatch):
    path = tmp_path / "ftms.db"
    upgrade = command.upgrade
    with monkeypatch.context() as patch:
        patch.setattr(session_module.command, "upgrade", lambda config, _: upgrade(config, "0001"))
        old = open_program_database(path)
    program_id = 1
    stamp = "'2026-12-24 12:00:00', 'Sam', '2026-12-24 12:00:00', 'Sam'"
    with old.begin() as session:
        session.execute(
            text(f"INSERT INTO program VALUES (1, 'Demo', 'X', '1', '', '', 'SI', 0, {stamp})")
        )
        session.execute(text(f"INSERT INTO configuration VALUES (1, 1, 'Clean', '', {stamp})"))
        session.execute(
            text(
                "INSERT INTO flight_test_requirement VALUES (1, 1, 1, 'Stall', 'Performance',"
                " 'Dana', 'Objective', 'Speed', 3000, 6000, 100, 200, 'KCAS', 20000, 25, 1,"
                f" 'Criteria', 'High', '', 'Submitted', NULL, {stamp})"
            )
        )

    new = open_program_database(path)
    services = create_services(new, open_library_database(), open_crew_database())
    [requirement] = services.requirements.find(program_id)
    assert (requirement.content.title, requirement.content.alt_max_m) == ("Stall", 6000)
    assert requirement.configuration_name == "Clean"
    with new() as session:
        migration = MigrationContext.configure(session.connection())
        assert compare_metadata(migration, Base.metadata) == []


def test_SRS_AC_001_upgrade_moves_typed_aircraft_to_the_list(tmp_path, monkeypatch):
    """Two programs with the same aircraft share it, and each flight gets its aircraft."""
    path = tmp_path / "ftms.db"
    upgrade = command.upgrade
    with monkeypatch.context() as patch:
        patch.setattr(session_module.command, "upgrade", lambda config, _: upgrade(config, "0005"))
        old = open_program_database(path)
    stamp = "'2026-12-24 12:00:00', 'Sam', '2026-12-24 12:00:00', 'Sam'"
    with old.begin() as session:
        for number, serial in ((1, "SN 1"), (2, "SN 2"), (3, "SN 1")):
            values = f"{number}, 'P{number}', 'DX', '{serial}', '', '', 'SI', 0"
            session.execute(text(f"INSERT INTO program VALUES ({values}, {stamp})"))
        session.execute(
            text(
                "INSERT INTO flight (id, program_id, flight_number, planned_date, pilot, copilot,"
                " fte, status, debrief_summary, created_at, created_by, updated_at, updated_by)"
                f" VALUES (1, 2, 'F1', '2026-12-24', 'Pat', '', 'Sam', 'Planned', '', {stamp})"
            )
        )

    new = open_program_database(path)
    names = {item.details.name: item.aircraft[0].name for item in ProgramService(new).all()}
    assert names == {"P1": "DX, SN 1", "P2": "DX, SN 2", "P3": "DX, SN 1"}
    assert len(AircraftService(new).find()) == 2
    assert SequenceService(new).get(1).aircraft.name == "DX, SN 2"


def test_SRS_TP_002_upgrade_keeps_the_ids_of_existing_points(tmp_path, monkeypatch, fte):
    """A printed ID stays the same. Imported tests get their ID from the document."""
    path = tmp_path / "ftms.db"
    upgrade = command.upgrade
    with monkeypatch.context() as patch:
        patch.setattr(session_module.command, "upgrade", lambda config, _: upgrade(config, "0007"))
        old = open_program_database(path)
    stamp = "'2026-12-24 12:00:00', 'Sam', '2026-12-24 12:00:00', 'Sam'"
    stamps = "created_at, created_by, updated_at, updated_by"
    documents = (("", ""), ("D-TP-2026 (Rev A)", "D-003"), ("D-TP-2026 (Rev B)", "D-003"))
    with old.begin() as session:
        session.execute(
            text(
                "INSERT INTO program (id, name, description, objectives, unit_system,"
                f" archived, {stamps}) VALUES (1, 'Demo', '', '', 'SI', 0, {stamp})"
            )
        )
        for number, (document, reference) in enumerate(documents, start=1):
            session.execute(
                text(
                    "INSERT INTO flight_test_requirement (id, program_id, ftr_number, title,"
                    " discipline, requester, objective, parameters, speed_type, success_criteria,"
                    f" priority, cert_reference, source_document, source_ref, status, {stamps})"
                    f" VALUES ({number}, 1, {number}, 'Stall', 'Performance', 'Dana', 'O', 'P',"
                    f" 'KCAS', 'C', 'High', '', '{document}', '{reference}', 'Planned', {stamp})"
                )
            )
        session.execute(
            text(
                "INSERT INTO test_point (id, program_id, technique_code, tp_number, title,"
                f" speed_type, data_requirements, notes, runs_required, status, {stamps})"
                f" VALUES (1, 1, 'STALL', 1, 'Stall', 'KCAS', '', '', 1, 'Planned', {stamp})"
            )
        )
        session.execute(text(f"INSERT INTO test_point_requirement VALUES (1, 1, {stamp})"))
        session.execute(text(f"INSERT INTO test_point_counter VALUES (1, 'STALL', 1, {stamp})"))

    services = create_services(
        open_program_database(path), open_library_database(), open_crew_database()
    )
    numbers = [item.number for item in services.requirements.find(1)]
    assert numbers == ["FTR-001", "D-TP-003", "D-2-TP-003"]
    [point] = services.points.find(1)
    assert (point.number, point.content.technique_code) == ("STALL-01", "STALL")
    [new] = services.points.create(1, [point.content], fte)
    assert services.points.get(new).number == "FTR-001-01"
