"""Write docs/RTM.md: each SRS requirement with its design element and tests (SRS section 7).

Run it with `uv run python tools/rtm.py` after changing the SRS or the tests.
"""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
_ROW = re.compile(r"^\| (SRS-[A-Z]+-\d{3}) \|.*?\| ([TDIA]) \|(?: (.+?) \|)?$", re.MULTILINE)
_METHODS = {"T": "Test", "D": "Demonstration", "I": "Inspection", "A": "Analysis"}
_DESIGN = {
    "PRG": "services/programs.py, overview.py",
    "FTR": "services/requirements.py, requirement_import.py, documents/requirement_reader.py",
    "TP": "services/test_points.py, test_matrix.py, limits.py",
    "HA": "services/hazards.py, risk.py, coverage.py",
    "HL": "services/library.py, domain/envelope.py",
    "CARD": "services/test_cards.py, documents/sequence_pdf.py",
    "SEQ": "services/sequencing.py, coverage.py, documents/sequence_pdf.py",
    "LOG": "services/flight_log.py",
    "RPT": "documents/post_flight_report.py",
    "TRC": "services/traceability.py, documents/csv_export.py",
    "DAT": "services/sample.py",
    "AC": "services/aircraft.py, programs.py, sequencing.py",
    "CREW": "services/crew.py, data/crew_models.py",
    "DATA": "data/, services/audit.py, backup.py",
    "IF": "documents/, ui/widgets/export.py",
    "NFR": "SDD sections 3, 9 and 12 to 14",
}


def requirements() -> list[tuple[str, str, str]]:
    """ID, verification method and PRD requirement of every row in the SRS."""
    text = (ROOT / "docs" / "SRS.md").read_text(encoding="utf-8")
    return [(number, method, prd or "") for number, method, prd in _ROW.findall(text)]


def tests_by_requirement() -> dict[str, list[str]]:
    """Tests per SRS ID. An ID counts in a test's name or in its body."""
    found: dict[str, list[str]] = {}
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        if path.name == "test_rtm.py":
            continue
        for chunk in re.split(r"^(?=def )", path.read_text(encoding="utf-8"), flags=re.M):
            name = re.match(r"def (test_\w+)", chunk)
            if name is None:
                continue
            for group, number in sorted(set(re.findall(r"SRS[_-]([A-Z]+)[_-](\d{3})", chunk))):
                file = path.relative_to(ROOT / "tests").as_posix()
                entry = f"`{file}::{name[1]}`"
                found.setdefault(f"SRS-{group}-{number}", []).append(entry)
    return found


def build() -> str:
    tests = tests_by_requirement()
    lines = [
        "# Requirements Traceability Matrix (RTM): Phase 1",
        "",
        "Written by `tools/rtm.py` from `SRS.md` and the tests. Do not edit it by hand.",
        "",
        "Requirements verified by demonstration, inspection or analysis are checked by the owner. "
        "A test listed for them is extra evidence.",
        "",
        "| SRS | PRD | Design | Verification | Automated tests |",
        "|---|---|---|---|---|",
    ]
    for number, method, prd in requirements():
        design = _DESIGN[number.split("-")[1]]
        names = "<br>".join(tests.get(number, [])) or "None"
        lines.append(f"| {number} | {prd or '—'} | {design} | {_METHODS[method]} | {names} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "docs" / "RTM.md").write_text(build(), encoding="utf-8", newline="\n")
