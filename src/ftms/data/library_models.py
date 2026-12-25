"""Tables of the hazard library, hazard_library.db (SDD section 8.2)."""

from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ftms.data.program_models import Stamped, UtcDateTime


class LibraryBase(DeclarativeBase):
    type_annotation_map = {datetime: UtcDateTime}


class TechniqueRow(LibraryBase):
    """The starter list of techniques. Points and hazards can also use other words (SRS-TP-004)."""

    __tablename__ = "technique"

    code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    description: Mapped[str]


class HazardRow(Stamped, LibraryBase):
    __tablename__ = "hazard"

    id: Mapped[int] = mapped_column(primary_key=True)
    hl_number: Mapped[int] = mapped_column(unique=True)
    version: Mapped[int]
    description: Mapped[str]
    causes: Mapped[str]
    effects: Mapped[str]
    mitigations: Mapped[str]
    emergency_procedures: Mapped[str]
    default_severity: Mapped[int]
    default_probability: Mapped[str]
    active: Mapped[bool]

    tags: Mapped[list["HazardTagRow"]] = relationship(cascade="all, delete-orphan")


class HazardTagRow(LibraryBase):
    """Metadata of a hazard: technique (or ALL), region, phase, category or system."""

    __tablename__ = "hazard_tag"

    hazard_id: Mapped[int] = mapped_column(ForeignKey("hazard.id"), primary_key=True)
    tag_type: Mapped[str] = mapped_column(primary_key=True)
    tag_value: Mapped[str] = mapped_column(primary_key=True)


class HazardHistoryRow(LibraryBase):
    """An earlier version of a hazard, as it was before a change (SRS-HL-004)."""

    __tablename__ = "hazard_history"

    hazard_id: Mapped[int] = mapped_column(ForeignKey("hazard.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    snapshot_json: Mapped[str]
    changed_by: Mapped[str]
    changed_at: Mapped[datetime]
