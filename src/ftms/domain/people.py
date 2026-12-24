"""Who is using the app. Phase 1 has no login: the user picks a name and role (SRS 2.2)."""

from dataclasses import dataclass
from enum import StrEnum

from ftms.domain.errors import ValidationError


class Role(StrEnum):
    DISCIPLINE_ENGINEER = "Discipline engineer"
    FTE = "Flight test engineer"
    APPROVER = "Approver"


class CrewFunction(StrEnum):
    PILOT = "Pilot"
    FTE = "Flight test engineer"


class Affiliation(StrEnum):
    COMPANY = "Company"
    AUTHORITY = "Authority"
    MILITARY = "Military"


@dataclass(frozen=True)
class Actor:
    name: str
    role: Role

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", self.name.strip())
        if not self.name:
            raise ValidationError("Name is required.")

    def __str__(self) -> str:
        return f"{self.name} ({self.role})"
