"""What every screen shares: the services, the open program and who is acting."""

from PySide6.QtCore import QObject, Signal

from ftms.domain.people import Actor
from ftms.services.container import Services
from ftms.services.programs import Program


class AppContext(QObject):
    changed = Signal()  # the open program, its data or the actor changed

    def __init__(self, services: Services) -> None:
        super().__init__()
        self.programs = services.programs
        self.aircraft = services.aircraft
        self.crew = services.crew
        self.requirements = services.requirements
        self.points = services.points
        self.hazards = services.hazards
        self.cards = services.cards
        self.flights = services.flights
        self.logs = services.logs
        self.traceability = services.traceability
        self.backup = services.backup
        self.services = services
        self.overview = services.overview
        self.library = services.library
        self.actor: Actor | None = None
        self.program: Program | None = None
        saved = self.programs.all()
        if saved and not saved[0].archived:
            self.program = saved[0]

    def open_program(self, program_id: int) -> None:
        self.program = self.programs.get(program_id)
        self.changed.emit()

    def set_actor(self, actor: Actor) -> None:
        self.actor = actor
        self.changed.emit()

    def refresh(self) -> None:
        """Read the open program again after a change."""
        if self.program is not None:
            self.program = self.programs.get(self.program.id)
        self.changed.emit()
