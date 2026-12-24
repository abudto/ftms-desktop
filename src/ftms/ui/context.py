"""What every screen shares: the services, the open program and who is acting."""

from PySide6.QtCore import QObject, Signal

from ftms.domain.people import Actor
from ftms.services.overview import OverviewService
from ftms.services.programs import Program, ProgramService
from ftms.services.requirements import RequirementService


class AppContext(QObject):
    changed = Signal()  # the open program, its data or the actor changed

    def __init__(
        self,
        programs: ProgramService,
        requirements: RequirementService,
        overview: OverviewService,
    ) -> None:
        super().__init__()
        self.programs = programs
        self.requirements = requirements
        self.overview = overview
        self.actor: Actor | None = None
        self.program: Program | None = None
        saved = programs.all()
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
