import csv
import time

import pytest
from pypdf import PdfReader

from ftms.documents.csv_export import write_traceability_csv
from ftms.documents.ftha_pdf import write_ftha_pdf
from ftms.documents.post_flight_report import write_post_flight_report
from ftms.documents.sequence_pdf import write_sequence_pdf
from ftms.domain.errors import ValidationError
from ftms.domain.statuses import FlightStatus, FthaStatus, TestPointStatus
from ftms.services.inputs import CardInput
from ftms.services.sample import load_sample


@pytest.fixture
def sample(services):
    return services.programs.get(load_sample(services))


def pages(path):
    return [" ".join(page.extract_text().split()) for page in PdfReader(path).pages]


def test_SRS_SEQ_008_sequence_pdf_has_a_summary_and_every_card_in_order(services, sample, tmp_path):
    [_, flight] = services.flights.find(sample.id)
    path = tmp_path / "sequence.pdf"
    write_sequence_pdf(path, sample, services.flights.for_document(flight.id))
    summary, first, second = pages(path)
    assert "Test sequence, flight F002" in summary
    assert summary.index("FTR-001-02") < summary.index("FTR-001-03")
    for text, position, number in ((first, 1, "FTR-001-02"), (second, 2, "FTR-001-03")):
        assert "Flight F002" in text and f"Card {position} of 2" in text and number in text
    assert "20,000 ft" in first and "THA-001 rev 0, risk Low" in first
    assert "1. Trim in level flight" in first and "±200 ft" in first
    width, height = PdfReader(path).pages[0].mediabox[2:]  # SRS-CARD-003: A5 portrait
    assert (round(width / 72 * 25.4), round(height / 72 * 25.4)) == (148, 210)


def test_SRS_SEQ_008_long_card_keeps_its_heading_on_the_next_page(
    services, sample, cards, tmp_path, fte
):
    [_, flight] = services.flights.find(sample.id)
    steps = "\n".join(f"Step <{number}> & more" for number in range(80))
    card = flight.items[0].card
    cards.update(card.id, CardInput(procedure_steps=steps, abort_criteria="None"), fte)
    path = tmp_path / "sequence.pdf"
    write_sequence_pdf(path, sample, services.flights.for_document(flight.id))
    found = [text for text in pages(path) if "Card 1 of 2" in text]
    assert len(found) >= 2
    assert "Step <79> & more" in " ".join(found)


def test_SRS_NFR_004_pdf_with_20_cards_is_quick(
    services, program, new_flight, new_card, flights, tmp_path
):
    flight = new_flight(card_ids=[new_card() for _ in range(20)])
    start = time.perf_counter()
    path = tmp_path / "sequence.pdf"
    write_sequence_pdf(path, services.programs.get(program.id), flights.for_document(flight))
    assert time.perf_counter() - start < 5
    assert len(PdfReader(path).pages) >= 21


@pytest.mark.parametrize("page_size", ["A4", "Letter"])
def test_SRS_RPT_002_report_contains_every_part(services, sample, tmp_path, page_size):
    [flight, _] = services.flights.find(sample.id)
    assert flight.status is FlightStatus.CLOSED
    path = tmp_path / "report.pdf"
    write_post_flight_report(path, sample, services.logs.get(flight.id), page_size)
    text = " ".join(pages(path))
    for expected in (
        "Post-flight report, flight F001",
        "Pilot Pat Pilot, co-pilot Chris Crew, FTE Sam Sample",
        "2026-12-21 09:05Z",
        "33,500 lb",
        "Planned Flown Good Repeat Abort No-test 3 3 2 1 0 0",
        "must be repeated",
        "Fuel flow reading on engine 2",
        "FTR-001-02: Level acceleration, cruise (Repeat)",
        "FTR-003: Radio function in flight, Planned to Satisfied",
        "Light turbulence",
    ):
        assert expected in text


def test_SRS_RPT_001_open_flight_has_no_report(services, sample, tmp_path):
    [_, flight] = services.flights.find(sample.id)
    path = tmp_path / "report.pdf"
    with pytest.raises(ValidationError, match="Close the flight"):
        write_post_flight_report(path, sample, services.logs.get(flight.id), "A4")
    assert not path.exists()


def test_SRS_HA_014_ftha_pdf_shows_whether_it_is_approved(services, sample, tmp_path):
    for ftha in services.hazards.find(sample.id):
        path = tmp_path / "ftha.pdf"
        write_ftha_pdf(path, sample, ftha, "A4")
        text = " ".join(pages(path))
        assert ftha.label in text and ftha.hazards[0].content.description[:20] in text
        approved = ftha.status is FthaStatus.APPROVED
        assert ("NOT APPROVED" in text) is not approved
        assert ("Alex Approver" in text) is approved


def test_SRS_TRC_002_matrix_can_be_filtered_and_exported(services, sample, tmp_path):
    trace = services.traceability
    rows = trace.rows(sample.id)
    assert len(rows) == 6
    repeated = next(row for row in rows if row.point == "FTR-001-02")
    assert repeated.flights == (("F001", "Repeat"), ("F002", "Not logged"))
    assert repeated.ftha == "THA-001 rev 0 (Approved)"
    assert {row.point for row in trace.rows(sample.id, requirement="FTR-002")} == {
        "FTR-002-01",
        "FTR-002-02",
    }
    cleared = trace.rows(sample.id, status=TestPointStatus.CLEARED)
    assert {row.point for row in cleared} == {"FTR-001-01", "FTR-003-01"}
    assert {row.point for row in trace.rows(sample.id, flight="F002")} == {
        "FTR-001-02",
        "FTR-001-03",
    }

    path = tmp_path / "matrix.csv"
    write_traceability_csv(path, rows)
    with path.open(encoding="utf-8", newline="") as file:  # SRS-IF-002
        found = list(csv.reader(file))
    assert found[0][:2] == ["Requirements", "Test point"]
    assert [tuple(row) for row in found[1:]] == [row.texts() for row in rows]
