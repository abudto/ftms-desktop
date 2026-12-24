import pytest

from ftms.domain.risk import (
    DEFAULT_RISK_MATRIX,
    Probability,
    RiskLevel,
    Severity,
    overall_risk,
    risk_level,
)

LOW, MEDIUM, HIGH = RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH

# Copied from SDD section 6.4. Columns: Negligible, Minor, Major, Hazardous, Catastrophic.
SDD_MATRIX = {
    "A": (MEDIUM, MEDIUM, HIGH, HIGH, HIGH),
    "B": (LOW, MEDIUM, MEDIUM, HIGH, HIGH),
    "C": (LOW, LOW, MEDIUM, MEDIUM, HIGH),
    "D": (LOW, LOW, LOW, MEDIUM, MEDIUM),
    "E": (LOW, LOW, LOW, LOW, MEDIUM),
}


@pytest.mark.parametrize("probability", Probability)
@pytest.mark.parametrize("severity", Severity)
def test_SRS_HA_007_default_matrix_matches_sdd(severity, probability):
    assert risk_level(severity, probability) == SDD_MATRIX[probability.value][severity - 1]


def test_SRS_HA_007_program_can_use_its_own_matrix():
    cell = (Severity.MINOR, Probability.REMOTE)
    matrix = {**DEFAULT_RISK_MATRIX, cell: HIGH}
    assert risk_level(*cell) == LOW
    assert risk_level(*cell, matrix) == HIGH


def test_SRS_HA_008_overall_risk_is_the_highest():
    assert overall_risk([LOW, HIGH, MEDIUM]) == HIGH


def test_overall_risk_needs_a_hazard():
    with pytest.raises(ValueError):
        overall_risk([])
