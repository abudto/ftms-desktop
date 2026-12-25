"""Controlled lists used by flight test requirements (SRS-FTR-001)."""

from enum import StrEnum


class Discipline(StrEnum):
    """The disciplines the app starts with. A requirement can name any other one."""

    AERODYNAMICS = "Aerodynamics"
    PERFORMANCE = "Performance"
    STRUCTURES = "Structures"
    PROPULSION = "Propulsion"
    SYSTEMS = "Systems"


class Priority(StrEnum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class SpeedType(StrEnum):
    KCAS = "KCAS"
    MACH = "Mach"
