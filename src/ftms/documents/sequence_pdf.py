"""The test sequence with all its cards, for a kneeboard (SRS-SEQ-008, SRS-CARD-003)."""

from pathlib import Path

from reportlab.lib.pagesizes import A5
from reportlab.platypus.doctemplate import NextPageTemplate
from reportlab.platypus.flowables import Flowable, PageBreak, Spacer

from ftms.documents.layout import (
    HEADING,
    LARGE,
    SMALL,
    TITLE,
    content_width,
    fields,
    grid,
    page_template,
    paragraph,
    write,
)
from ftms.domain.units import UnitSystem
from ftms.services.conditions import NOT_SPECIFIED, condition_rows, conditions_line
from ftms.services.programs import Program
from ftms.services.sequencing import Flight, SequenceItem
from ftms.services.test_points import Point

_MARGIN_MM = 9.0


def write_sequence_pdf(path: Path, program: Program, flight: Flight) -> None:
    """Write a summary page and then every card, in sequence order."""
    width = content_width(A5, _MARGIN_MM)
    units = program.details.unit_system
    name, count = program.details.name, len(flight.items)
    left = f"Flight {flight.number}"
    templates = [page_template("summary", A5, _MARGIN_MM, left, "Test sequence")]
    story = _summary(program, flight, width)
    for position, item in enumerate(flight.items, start=1):
        # A template of its own keeps the heading right when a card needs a second page.
        right = f"{item.card.number}  |  Card {position} of {count}"
        templates.append(page_template(f"card{position}", A5, _MARGIN_MM, left, right))
        story += [NextPageTemplate(f"card{position}"), PageBreak()]
        story += _card(name, item, units, width)
    write(path, f"Test sequence, flight {flight.number}", templates, story)


def _summary(program: Program, flight: Flight, width: float) -> list[Flowable]:
    details = program.details
    rows = [
        ("Program", details.name),
        ("Aircraft", flight.aircraft.name),
        ("Planned date", flight.planned_date.isoformat()),
        ("Configuration", flight.configuration_name or NOT_SPECIFIED),
        ("Pilot", flight.pilot),
        ("Co-pilot", flight.copilot or "None"),
        ("FTE", flight.fte),
    ]
    cards = [
        (
            str(position),
            item.card.number,
            f"{item.card.point.number}: {item.card.point.content.title}\n"
            f"{conditions_line(item.card.point, details.unit_system)}",
            item.card.risk.name.capitalize() if item.card.risk else "Not rated",
        )
        for position, item in enumerate(flight.items, start=1)
    ]
    story: list[Flowable] = [
        paragraph(f"Test sequence, flight {flight.number}", TITLE),
        fields(rows, width),
        paragraph("Cards in order", HEADING),
        grid(["#", "Card", "Test point", "Risk"], cards, [6, 15, 60, 14], width),
    ]
    warnings = [*flight.warnings, *flight.buildup_warnings]
    if warnings:
        story.append(paragraph("Warnings", HEADING))
        story += [paragraph(text, SMALL) for text in warnings]
    if flight.buildup_acknowledged_by:
        text = f"Build-up warning acknowledged by {flight.buildup_acknowledged_by}."
        story.append(paragraph(text, SMALL))
    return story


def _card(program_name: str, item: SequenceItem, units: UnitSystem, width: float) -> list[Flowable]:
    card, content = item.card, item.card.content
    steps = [line.strip() for line in content.procedure_steps.splitlines() if line.strip()]
    story: list[Flowable] = [
        paragraph(card.point.content.title, TITLE),
        fields(
            [
                ("Program", program_name),
                ("Test point", _point_text(card.point)),
                ("Requirements", ", ".join(card.point.requirement_numbers)),
                ("Hazard analysis", card.ftha_text),
            ],
            width,
            SMALL,
        ),
        Spacer(0, 5),
        paragraph("Target conditions", HEADING),
        fields(condition_rows(card.point, units), width, LARGE),
    ]
    if content.tolerances:
        story.append(paragraph(f"Tolerances: {content.tolerances}"))
    story.append(paragraph("Procedure", HEADING))
    story += [paragraph(f"{number}. {step}") for number, step in enumerate(steps, start=1)]
    for heading, text in (
        ("Data to record", content.data_to_record),
        ("Limits", content.limits),
        ("Abort criteria", content.abort_criteria),
    ):
        story.append(paragraph(heading, HEADING))
        story.append(paragraph(text or NOT_SPECIFIED))
    return story


def _point_text(point: Point) -> str:
    technique = point.content.technique_code
    return f"{point.number} ({technique})" if technique else point.number
