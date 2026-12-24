"""The post-flight report of a closed flight (SRS-RPT-001, SRS-RPT-002)."""

from collections import Counter
from pathlib import Path

from reportlab.platypus.flowables import Flowable

from ftms.documents.layout import (
    HEADING,
    PAGE_SIZES,
    TITLE,
    content_width,
    fields,
    grid,
    page_template,
    paragraph,
    write,
)
from ftms.domain.errors import ValidationError
from ftms.domain.statuses import PointResult
from ftms.domain.units import Quantity, UnitSystem, format_quantity
from ftms.services.audit import format_utc
from ftms.services.conditions import NOT_SPECIFIED, conditions_line
from ftms.services.flight_log import CardLog, FlightLog
from ftms.services.programs import Program

_MARGIN_MM = 16.0


def write_post_flight_report(path: Path, program: Program, log: FlightLog, page_size: str) -> None:
    flight, units = log.flight, program.details.unit_system
    if not flight.closed:
        raise ValidationError("Close the flight first. The report is made from a closed log.")
    size = PAGE_SIZES[page_size]
    width = content_width(size, _MARGIN_MM)
    title = f"Post-flight report, flight {flight.number}"
    template = page_template("page", size, _MARGIN_MM, title, program.details.name)
    results = Counter(item.log.result for item in log.cards if item.log)
    flown = len(log.cards) - results[PointResult.NO_TEST]
    counts = [
        str(value)
        for value in (
            len(log.cards),
            flown,
            results[PointResult.GOOD],
            results[PointResult.REPEAT],
            results[PointResult.ABORT],
            results[PointResult.NO_TEST],
        )
    ]
    anomalies = [
        (item.card.number, item.card.point.number, item.log.anomalies)
        for item in log.cards
        if item.log and item.log.anomalies
    ]
    repeats = [
        f"{item.card.point.number}: {item.card.point.content.title} ({item.log.result})"
        for item in log.cards
        if item.log and item.log.result is not PointResult.GOOD
    ]
    entries = [
        (
            format_utc(entry.timestamp),
            entry.text + (" (note added after closing)" if entry.after_closing else ""),
            entry.author,
        )
        for entry in log.entries
    ]
    story: list[Flowable] = [
        paragraph(title, TITLE),
        fields(_flight_rows(program, log, units), width),
        paragraph("Summary", HEADING),
        grid(["Planned", "Flown", "Good", "Repeat", "Abort", "No-test"], [counts], [1] * 6, width),
        paragraph("Debrief summary", HEADING),
        paragraph(log.debrief_summary or "No debrief summary was written."),
        paragraph("Test points and results", HEADING),
        grid(
            ["Card", "Test point", "Result", "On condition (UTC)", "Comments"],
            [_result_row(item, units) for item in log.cards],
            [12, 34, 12, 20, 34],
            width,
        ),
        paragraph("Anomalies", HEADING),
        grid(["Card", "Test point", "Anomaly"], anomalies, [12, 18, 80], width)
        if anomalies
        else paragraph("None."),
        paragraph("Points to repeat", HEADING),
        paragraph("\n".join(repeats) or "None."),
        paragraph("Requirements whose status changed", HEADING),
        paragraph("\n".join(log.requirement_changes) or "None."),
    ]
    if entries:
        story.append(paragraph("Log entries", HEADING))
        story.append(grid(["Time", "Entry", "By"], entries, [22, 70, 20], width))
    if log.warnings:
        story.append(paragraph("Warnings", HEADING))
        story.append(paragraph("\n".join(log.warnings)))
    write(path, title, [template], story)


def _flight_rows(program: Program, log: FlightLog, units: UnitSystem) -> list[tuple[str, str]]:
    details = log.details

    def weight(value: float | None) -> str:
        return NOT_SPECIFIED if value is None else format_quantity(value, Quantity.WEIGHT, units)

    takeoff, landing = details.takeoff_utc, details.landing_utc
    return [
        ("Aircraft", f"{program.details.aircraft_type}, {program.details.aircraft_serial}"),
        ("Configuration", log.flight.configuration_name or NOT_SPECIFIED),
        ("Crew", f"Pilot {details.pilot}, co-pilot {details.copilot or 'none'}, FTE {details.fte}"),
        ("Takeoff", format_utc(takeoff) if takeoff else NOT_SPECIFIED),
        ("Landing", format_utc(landing) if landing else NOT_SPECIFIED),
        ("Takeoff weight", weight(details.takeoff_weight_kg)),
        ("Fuel at takeoff", weight(details.fuel_kg)),
        ("Log closed", f"{format_utc(log.closed_at)}, by {log.closed_by}" if log.closed_at else ""),
    ]


def _result_row(item: CardLog, units: UnitSystem) -> tuple[str, ...]:
    point, log = item.card.point, item.log
    what = f"{point.number}: {point.content.title}\n{conditions_line(point, units)}"
    if log is None:
        return (item.card.number, what, "", "", "")
    times = [log.on_condition_start_utc, log.on_condition_end_utc]
    shown = " to ".join(time.strftime("%H:%M") if time else "?" for time in times)
    comments = [("Pilot", log.pilot_comments), ("FTE", log.fte_comments)]
    return (
        item.card.number,
        what,
        log.result,
        shown if any(times) else "",
        "\n".join(f"{who}: {text}" for who, text in comments if text),
    )
