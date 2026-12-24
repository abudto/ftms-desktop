import pytest

from ftms.documents.requirement_reader import join_lines, read_requirements
from ftms.domain.errors import ValidationError


def test_SRS_FTR_009_every_part_of_a_requirement_is_read(requirement_pdf):
    document = read_requirements(requirement_pdf())
    assert (document.document_id, document.team) == ("FTR-DEMO-01 (Rev A)", "Flight Performance")
    stall, climb = document.requirements
    assert (stall.reference, stall.title) == ("FTR-DEMO-001", "Stall Speed Determination")
    assert stall.objective == "Find the reference speed VSR."  # the subscript is in its place
    assert stall.regulation == "CS 1.2"
    assert stall.parameters == "Air data: Nose boom.\nSampling Rate: 20 Hz."
    steps = stall.procedure.splitlines()
    assert len(steps) == 2  # a wrapped step stays one step
    assert steps[0].startswith("Trim at 1.3 VS. Hold it.")
    assert climb.prerequisites == "Scales checked.\nRequires FTR-001"
    assert stall.success_criteria == "Pass: Within 1.5 kt.\nFail: More."
    assert stall.conditions[0] == {
        "Condition ID": "STL-01",
        "Configuration": "Clean — VS1",
        "Weight & CG": "MTOW & Light Wt / Fwd CG",
        "Entry Rate": "3 points at 1 kt/sec",
    }
    assert len(climb.conditions) == 3


def test_SRS_FTR_009_matrix_can_go_on_over_a_page(requirement_pdf):
    header, *_ = [("Condition ID", "Flight Segment", "Power", "Altitude & Speed")]
    rows = [(f"CLB-{n:02d}", "Climb", "MCL", "5,000 ft") for n in range(1, 61)]
    [_, climb] = read_requirements(requirement_pdf(climb=(header, *rows))).requirements
    assert [row["Condition ID"] for row in climb.conditions] == [row[0] for row in rows]


def test_SRS_FTR_009_unreadable_files_are_refused(tmp_path, requirement_pdf):
    text = tmp_path / "text.pdf"
    text.write_text("This is not a PDF")
    with pytest.raises(ValidationError, match="cannot be read"):
        read_requirements(text)
    with pytest.raises(ValidationError, match="Document ID"):
        read_requirements(requirement_pdf(document=" "))
    double = (("Condition ID", "Power"), ("CLB-01", "MCL"), ("CLB-01", "MTO"))
    with pytest.raises(ValidationError, match="FTR-DEMO-002 has a condition without an ID"):
        read_requirements(requirement_pdf(climb=double))


def test_SRS_FTR_009_other_pdfs_are_refused(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    canvas = Canvas(str(tmp_path / "other.pdf"))
    canvas.drawString(72, 700, "FTR-DEMO-001 is only mentioned here")
    canvas.save()
    with pytest.raises(ValidationError, match="No flight test requirements were found"):
        read_requirements(tmp_path / "other.pdf")


def test_wrapped_lines_are_joined():
    assert join_lines(["Saw-", "Tooth"]) == "Saw-Tooth"
    assert join_lines(["VMO/", "MMO"]) == "VMO/MMO"
    assert join_lines(["V2 -", "5 kt"]) == "V2 - 5 kt"
