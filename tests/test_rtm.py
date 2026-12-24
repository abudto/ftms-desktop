import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent.parent
_spec = importlib.util.spec_from_file_location("rtm", ROOT / "tools" / "rtm.py")
rtm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rtm)


def test_SRS_NFR_006_every_requirement_marked_T_has_a_test():
    rows = rtm.requirements()
    srs = (ROOT / "docs" / "SRS.md").read_text(encoding="utf-8")
    assert len(rows) == srs.count("\n| SRS-")  # no row was skipped
    tests = rtm.tests_by_requirement()
    assert [number for number, method, _ in rows if method == "T" and number not in tests] == []


def test_SRS_NFR_006_rtm_is_up_to_date():
    written = (ROOT / "docs" / "RTM.md").read_text(encoding="utf-8")
    assert written == rtm.build(), "Run: uv run python tools/rtm.py"
