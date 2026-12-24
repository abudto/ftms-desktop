"""Risk levels of the hazards in an analysis, from the program's matrix (SRS-HA-007)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ftms.data.program_models import FthaHazardRow, FthaRow, RiskMatrixCellRow
from ftms.domain.risk import Probability, RiskLevel, RiskMatrix, Severity, risk_level
from ftms.domain.statuses import FthaStatus


def risk_cells(session: Session, program_id: int) -> list[RiskMatrixCellRow]:
    query = select(RiskMatrixCellRow).where(RiskMatrixCellRow.program_id == program_id)
    return [*session.scalars(query)]


def read_risk_matrix(session: Session, program_id: int) -> RiskMatrix:
    return {
        (Severity(row.severity), Probability(row.probability)): RiskLevel(row.risk_level)
        for row in risk_cells(session, program_id)
    }


def rate(row: FthaHazardRow, matrix: RiskMatrix) -> None:
    """Set both risk levels of a hazard. A missing rating gives no level."""

    def level(severity: int | None, probability: str | None) -> int | None:
        if severity is None or probability is None:
            return None
        return int(risk_level(Severity(severity), Probability(probability), matrix))

    row.risk_before = level(row.severity_before, row.probability_before)
    row.risk_after = level(row.severity_after, row.probability_after)


def recalculate_open(session: Session, program_id: int) -> None:
    """Apply a changed matrix to analyses that nobody has to approve or has approved yet."""
    matrix = read_risk_matrix(session, program_id)
    query = select(FthaRow).where(
        FthaRow.program_id == program_id,
        FthaRow.status.in_((FthaStatus.DRAFT, FthaStatus.REJECTED)),
    )
    for ftha in session.scalars(query):
        for hazard in ftha.hazards:
            rate(hazard, matrix)
