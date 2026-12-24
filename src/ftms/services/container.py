"""Opens the databases and creates the services on top of them."""

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from ftms.config import CREW_DATABASE, LIBRARY_DATABASE, PROGRAM_DATABASE
from ftms.data.session import open_crew_database, open_library_database, open_program_database
from ftms.services.aircraft import AircraftService
from ftms.services.backup import BackupService
from ftms.services.crew import CrewService
from ftms.services.flight_log import FlightLogService
from ftms.services.hazards import HazardService
from ftms.services.library import LibraryService
from ftms.services.overview import OverviewService
from ftms.services.programs import ProgramService
from ftms.services.requirements import RequirementService
from ftms.services.sequencing import SequenceService
from ftms.services.test_cards import CardService
from ftms.services.test_points import PointService
from ftms.services.traceability import TraceabilityService


@dataclass(frozen=True)
class Services:
    programs: ProgramService
    aircraft: AircraftService
    crew: CrewService
    requirements: RequirementService
    points: PointService
    hazards: HazardService
    cards: CardService
    flights: SequenceService
    logs: FlightLogService
    traceability: TraceabilityService
    backup: BackupService
    overview: OverviewService
    library: LibraryService


def open_services(folder: Path) -> Services:
    return create_services(
        open_program_database(folder / PROGRAM_DATABASE),
        open_library_database(folder / LIBRARY_DATABASE),
        open_crew_database(folder / CREW_DATABASE),
    )


def create_services(
    program_db: sessionmaker[Session],
    library_db: sessionmaker[Session],
    crew_db: sessionmaker[Session],
) -> Services:
    library = LibraryService(library_db)
    points = PointService(program_db, library)
    return Services(
        programs=ProgramService(program_db),
        aircraft=AircraftService(program_db),
        crew=CrewService(crew_db),
        requirements=RequirementService(program_db, points),
        points=points,
        hazards=HazardService(program_db, library),
        cards=CardService(program_db),
        flights=SequenceService(program_db),
        logs=FlightLogService(program_db),
        traceability=TraceabilityService(program_db),
        backup=BackupService(program_db),
        overview=OverviewService(program_db),
        library=library,
    )
