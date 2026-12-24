import sqlite3

import pytest

from ftms.data.session import open_crew_database, open_library_database, open_program_database
from ftms.domain.errors import SafetyGateError, ValidationError
from ftms.domain.statuses import FthaStatus
from ftms.services.container import create_services
from ftms.services.sample import load_sample


def test_SRS_DAT_002_sample_shows_the_safety_gate(services, fte):
    program = load_sample(services)
    statuses = [ftha.status for ftha in services.hazards.find(program)]
    assert statuses.count(FthaStatus.DRAFT) == 1
    stall = next(c for c in services.cards.find(program) if c.point.number == "FTR-002-01")
    [_, planned] = services.flights.find(program)
    with pytest.raises(SafetyGateError, match="which is Draft"):
        services.flights.add_card(planned.id, stall.id, fte)


def test_SRS_DAT_001_sample_is_loaded_once(services):
    load_sample(services)
    with pytest.raises(ValidationError, match="already"):
        load_sample(services)


def test_SRS_DATA_006_backup_is_one_complete_file(tmp_path):
    services = create_services(
        open_program_database(tmp_path / "ftms.db"), open_library_database(), open_crew_database()
    )
    program = load_sample(services)
    path = tmp_path / "backup.db"
    path.write_text("an older backup")
    services.backup.write(path)
    assert {item.name for item in tmp_path.iterdir()} >= {"ftms.db", "backup.db"}
    assert not (tmp_path / "backup.db.part").exists()

    with pytest.raises(ValidationError, match="in use"):
        services.backup.write(tmp_path / "ftms.db")

    restored = create_services(
        open_program_database(path), open_library_database(), open_crew_database()
    )
    assert len(restored.points.find(program)) == 6
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
