import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ftms.data import session as session_module
from ftms.data.library_models import LibraryBase
from ftms.data.program_models import Base, ConfigurationRow
from ftms.data.session import open_library_database, open_program_database
from ftms.services import audit
from ftms.services.inputs import ProgramInput
from ftms.services.programs import ProgramService
from ftms.services.requirements import RequirementService


@pytest.mark.parametrize(
    ("open_database", "base"),
    [(open_program_database, Base), (open_library_database, LibraryBase)],
)
def test_migrations_create_exactly_the_tables_in_the_models(open_database, base):
    with open_database()() as session:
        migration = MigrationContext.configure(session.connection())
        assert compare_metadata(migration, base.metadata) == []


def test_data_is_still_there_after_reopening_the_file(tmp_path, fte):
    path = tmp_path / "100% demo" / "ftms.db"
    path.parent.mkdir()
    details = ProgramInput(name="Demo", aircraft_type="DX-1", aircraft_serial="SN 001")
    ProgramService(open_program_database(path)).create(details, fte)

    [program] = ProgramService(open_program_database(path)).all()
    assert program.details == details


def test_foreign_keys_are_enforced(sessions, fte):
    row = ConfigurationRow(program_id=999, name="X", description="", **audit.created(fte))
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(row)


def test_upgrade_keeps_requirements_saved_by_the_first_version(tmp_path, monkeypatch, fte):
    path = tmp_path / "ftms.db"
    upgrade = command.upgrade
    with monkeypatch.context() as patch:
        patch.setattr(session_module.command, "upgrade", lambda config, _: upgrade(config, "0001"))
        old = open_program_database(path)
    details = ProgramInput(name="Demo", aircraft_type="DX-1", aircraft_serial="SN 001")
    program_id = ProgramService(old).create(details, fte)
    stamp = "'2026-12-24 12:00:00', 'Sam', '2026-12-24 12:00:00', 'Sam'"
    with old.begin() as session:
        session.execute(text(f"INSERT INTO configuration VALUES (1, 1, 'Clean', '', {stamp})"))
        session.execute(
            text(
                "INSERT INTO flight_test_requirement VALUES (1, 1, 1, 'Stall', 'Performance',"
                " 'Dana', 'Objective', 'Speed', 3000, 6000, 100, 200, 'KCAS', 20000, 25, 1,"
                f" 'Criteria', 'High', '', 'Submitted', NULL, {stamp})"
            )
        )

    new = open_program_database(path)
    [requirement] = RequirementService(new).find(program_id)
    assert (requirement.content.title, requirement.content.alt_max_m) == ("Stall", 6000)
    assert requirement.configuration_name == "Clean"
    with new() as session:
        migration = MigrationContext.configure(session.connection())
        assert compare_metadata(migration, Base.metadata) == []
