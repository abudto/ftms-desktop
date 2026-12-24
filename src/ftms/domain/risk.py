"""Risk matrix for hazard analyses (SDD section 6.4).

DEFAULT_RISK_MATRIX is only a starting point: each program can define its own.
"""

from collections.abc import Iterable, Mapping
from enum import Enum, IntEnum


class Severity(IntEnum):
    NEGLIGIBLE = 1
    MINOR = 2
    MAJOR = 3
    HAZARDOUS = 4
    CATASTROPHIC = 5


class Probability(Enum):
    FREQUENT = "A"
    PROBABLE = "B"
    REMOTE = "C"
    EXTREMELY_REMOTE = "D"
    EXTREMELY_IMPROBABLE = "E"


class RiskLevel(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3


type RiskMatrix = Mapping[tuple[Severity, Probability], RiskLevel]

# One row per probability; columns run from Negligible to Catastrophic.
_DEFAULT_ROWS = {
    Probability.FREQUENT: "MMHHH",
    Probability.PROBABLE: "LMMHH",
    Probability.REMOTE: "LLMMH",
    Probability.EXTREMELY_REMOTE: "LLLMM",
    Probability.EXTREMELY_IMPROBABLE: "LLLLM",
}
_LETTERS = {"L": RiskLevel.LOW, "M": RiskLevel.MEDIUM, "H": RiskLevel.HIGH}

DEFAULT_RISK_MATRIX: RiskMatrix = {
    (severity, probability): _LETTERS[letter]
    for probability, row in _DEFAULT_ROWS.items()
    for severity, letter in zip(Severity, row, strict=True)
}


def risk_level(
    severity: Severity, probability: Probability, matrix: RiskMatrix = DEFAULT_RISK_MATRIX
) -> RiskLevel:
    """Risk level of one hazard (SRS-HA-007)."""
    return matrix[severity, probability]


def overall_risk(levels: Iterable[RiskLevel]) -> RiskLevel:
    """Overall FTHA risk: the highest level among its hazards (SRS-HA-008)."""
    found = list(levels)
    if not found:
        raise ValueError("An FTHA needs at least one hazard to have an overall risk.")
    return max(found)
