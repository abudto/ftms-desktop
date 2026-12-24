"""Tables of the hazard library, hazard_library.db (SDD section 8.2)."""

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class LibraryBase(DeclarativeBase):
    pass


class TechniqueRow(LibraryBase):
    """The single list of test techniques, for test points and hazards (SRS-TP-004)."""

    __tablename__ = "technique"

    code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    description: Mapped[str]
