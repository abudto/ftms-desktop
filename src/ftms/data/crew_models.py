"""Tables of the crew database, crew.db (SDD section 8.3)."""

from datetime import datetime

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ftms.data.program_models import Stamped, UtcDateTime


class CrewBase(DeclarativeBase):
    type_annotation_map = {datetime: UtcDateTime}


class CrewRow(Stamped, CrewBase):
    __tablename__ = "crew_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    callsign: Mapped[str]
    function: Mapped[str]
    affiliation: Mapped[str | None]
    notes: Mapped[str]
    active: Mapped[bool]
