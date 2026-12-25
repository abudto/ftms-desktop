"""A hazard analysis as PDF, with its approval block (SRS-HA-014)."""

from pathlib import Path

from reportlab.lib.pagesizes import landscape
from reportlab.platypus.flowables import Flowable, Spacer

from ftms.documents.layout import (
    HEADING,
    LARGE,
    PAGE_SIZES,
    TITLE,
    content_width,
    fields,
    grid,
    page_template,
    paragraph,
    write,
)
from ftms.domain.risk import Probability, RiskLevel, Severity
from ftms.domain.statuses import FthaStatus
from ftms.services.aircraft import fleet_text
from ftms.services.audit import format_utc
from ftms.services.conditions import NOT_SPECIFIED, conditions_line
from ftms.services.hazards import Ftha
from ftms.services.programs import Program

_MARGIN_MM = 14.0


def write_ftha_pdf(path: Path, program: Program, ftha: Ftha, page_size: str) -> None:
    size = landscape(PAGE_SIZES[page_size])
    width = content_width(size, _MARGIN_MM)
    state = f"Status: {ftha.status}"
    if not ftha.is_current:
        state += ", replaced by a newer revision"
    template = page_template("page", size, _MARGIN_MM, f"{ftha.label}: {ftha.title}", state)
    risk = _risk(ftha.overall_risk)
    points = [
        (
            point.number,
            f"{point.content.title}. {conditions_line(point, program.details.unit_system)}",
        )
        for point in ftha.points
    ]
    hazards = [
        (
            item.content.description,
            item.content.causes,
            item.content.effects,
            _rating(
                item.content.severity_before, item.content.probability_before, item.risk_before
            ),
            item.content.mitigations,
            _procedures(item.content.minimizing_procedures, item.content.emergency_procedures),
            _rating(item.content.severity_after, item.content.probability_after, item.risk_after),
        )
        for item in ftha.hazards
    ]
    story: list[Flowable] = [paragraph(f"Flight test hazard analysis {ftha.label}", TITLE)]
    if ftha.status is not FthaStatus.APPROVED:
        story.append(paragraph("NOT APPROVED. Do not fly these test points.", LARGE))
    story += [
        fields(
            [
                ("Title", ftha.title),
                ("Program", f"{program.details.name}, {fleet_text(program.aircraft)}"),
                ("Techniques", ", ".join(ftha.techniques) or NOT_SPECIFIED),
                ("Overall risk after mitigation", risk),
            ],
            width,
        ),
        paragraph("Test points", HEADING),
        fields(points or [("None", "")], width),
        paragraph("Hazards", HEADING),
        grid(
            [
                "Hazard",
                "Causes",
                "Effects",
                "Risk before",
                "Mitigations",
                "Minimizing and emergency procedures",
                "Risk after",
            ],
            hazards,
            [16, 17, 14, 11, 22, 22, 11],
            width,
        ),
        Spacer(0, 8),
        paragraph("Approval", HEADING),
        fields(
            [
                ("Author", ftha.author),
                ("Approver", ftha.approver or "Not approved"),
                ("Approved", format_utc(ftha.approved_at) if ftha.approved_at else "Not approved"),
            ],
            width,
        ),
    ]
    write(path, f"{ftha.label}: {ftha.title}", [template], story)


def _risk(level: RiskLevel | None) -> str:
    return "Not rated" if level is None else level.name.capitalize()


def _rating(
    severity: Severity | None, probability: Probability | None, level: RiskLevel | None
) -> str:
    if severity is None or probability is None:
        return "Not rated"
    return f"{int(severity)}{probability.value}\n{_risk(level)}"


def _procedures(minimizing: str, emergency: str) -> str:
    parts = [("Minimizing", minimizing), ("Emergency", emergency)]
    return "\n".join(f"{name}: {text}" for name, text in parts if text)
