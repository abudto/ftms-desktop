"""Reads flight test requirements from the engineering team's PDF (SRS-FTR-009, SDD 7.6)."""

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import pdfplumber
from pdfplumber.page import Page

from ftms.domain.errors import ValidationError
from ftms.services.requirement_import import SourceDocument, SourceRequirement

MAX_PAGES = 300
_START = re.compile(r"(FTR-[A-Z0-9-]*\d+)\s*[•·|–—-]\s*\S")
_HEADING = re.compile(r"\d+\.\d+\s+\S")
_BULLET = re.compile(r"[•▪◦‣]\s*|\d{1,2}\.\s+")
_BULLET_CODE = "(cid:127)"  # how some programs write a bullet
_PAGE_FURNITURE = re.compile(r"DOC ID:|.*\bPage \d+ of \d+$")
# The section that a word in its heading stands for. The first match decides.
_SECTIONS = (
    ("conditions matrix", "conditions"),
    ("procedure", "procedure"),
    ("prerequisites", "recording"),
    ("data recording", "recording"),
    ("pass / fail", "criteria"),
    ("success criteria", "criteria"),
    ("instrumentation", "parameters"),
    ("equipment", "parameters"),
    ("regulation", "regulation"),
    ("objective", "objective"),
    ("purpose", "objective"),
)
type _Char = dict[str, Any]
type _Table = list[list[str]]
type _Item = tuple[str, bool] | _Table  # a line of text and whether it is bold, or a table


def read_requirements(path: Path) -> SourceDocument:
    try:
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise ValidationError(f"This PDF has more than {MAX_PAGES} pages.")
            items = [item for page in pdf.pages for item in _page_items(page)]
    except ValidationError:
        raise
    except Exception as error:  # the parser raises many kinds of errors on a damaged file
        raise ValidationError(
            f"{path.name} cannot be read. It may be damaged, protected or not a PDF."
        ) from error
    return _document(path, items)


def _document(path: Path, items: list[_Item]) -> SourceDocument:
    first = next((i for i, item in enumerate(items) if _starts(item)), None)
    if first is None:
        raise ValidationError(
            f"No flight test requirements were found in {path.name}. Each one must start with "
            "a line such as “FTR-PERF-001 • …”."
        )
    cover: dict[str, str] = {}
    index: dict[str, dict[str, str]] = {}
    for table in items[:first]:
        if not isinstance(table, list):
            continue
        if table[0][0].lower() == "ftr id":
            index = {row[0]: dict(zip(table[0], row, strict=False)) for row in table[1:]}
        else:
            for row in table:
                cover |= dict(zip(row[::2], row[1::2], strict=False))
    document_id = cover.get("Document ID", "")
    if not document_id:
        raise ValidationError(f"{path.name} has no “Document ID” in the table on its first page.")

    blocks: list[list[_Item]] = []
    for item in items[first:]:
        if _starts(item):
            blocks.append([])
        blocks[-1].append(item)
    requirements = tuple(_requirement(block, index) for block in blocks)
    references = [item.reference for item in requirements]
    double = next((item for item in references if references.count(item) > 1), None)
    if double is not None:
        raise ValidationError(f"{double} is in {path.name} twice.")
    return SourceDocument(document_id, cover.get("Originating Team", ""), requirements)


def _starts(item: _Item) -> bool:
    return isinstance(item, tuple) and item[1] and _START.match(item[0]) is not None


def _requirement(block: list[_Item], index: dict[str, dict[str, str]]) -> SourceRequirement:
    [(line, _), *rest] = block
    assert isinstance(line, str)
    match = _START.match(line)
    assert match is not None
    reference = match[1]
    title: list[str] = []
    texts: dict[str, list[str]] = {name: [] for _, name in _SECTIONS}
    rows: list[dict[str, str]] = []
    headings: list[str] = []
    section: str | None = "title"
    for item in rest:
        if isinstance(item, list):
            if section == "conditions":
                if item[0][0].lower() == "condition id":
                    [headings, *item] = item
                # A table that goes on over the page has the same columns.
                if headings and all(len(row) == len(headings) for row in item):
                    rows += [dict(zip(headings, row, strict=True)) for row in item]
            continue
        text, bold = item
        if bold and _HEADING.match(text):
            found = (name for word, name in _SECTIONS if word in text.lower())
            section = next(found, None)
        elif section == "title":
            title.append(text)
        elif section is not None:
            texts[section].append(text)
    if not rows:
        raise ValidationError(f"{reference} has no test conditions matrix that can be read.")
    ids = [next(iter(row.values())) for row in rows]
    if not all(ids) or len(set(ids)) < len(ids):
        raise ValidationError(f"{reference} has a condition without an ID, or an ID twice.")

    listed = index.get(reference, {})
    recording = _paragraphs(texts["recording"])
    prerequisites = [item for item in recording if item.lower().startswith("prerequisite")]
    sampling = [item for item in recording if item not in prerequisites]
    prerequisites = [item.partition(":")[2].strip() or item for item in prerequisites]
    dependency = listed.get("TC Dependency", "")
    return SourceRequirement(
        reference=reference,
        title=re.sub(r"^\d+\.\s+", "", join_lines(title)) or listed.get("Test Title", reference),
        objective="\n".join(_paragraphs(texts["objective"])),
        regulation=listed.get("Primary Regulation") or "\n".join(_paragraphs(texts["regulation"])),
        parameters="\n".join(_paragraphs(texts["parameters"]) + sampling),
        procedure="\n".join(_paragraphs(texts["procedure"])),
        prerequisites="\n".join(filter(None, [*prerequisites, dependency])),
        success_criteria="\n".join(_paragraphs(texts["criteria"])),
        conditions=tuple(rows),
    )


def _paragraphs(lines: Iterable[str]) -> list[str]:
    """Join wrapped lines. A bullet or a step number starts a new paragraph."""
    groups: list[list[str]] = []
    for line in lines:
        marker = _BULLET.match(line)
        if marker or not groups:
            groups.append([])
        groups[-1].append(line[marker.end() :] if marker else line)
    return [join_lines(group) for group in groups]


def join_lines(lines: Iterable[str]) -> str:
    text = ""
    for line in lines:
        # "Saw-" and "Tooth" belong together; "V2 -" and "5 kt" do not.
        joined = re.search(r"\w[-/]$", text) is not None
        text += line if joined or not text else f" {line}"
    return text


def _page_items(page: Page) -> Iterator[_Item]:
    """Lines and tables from top to bottom, without the page header and footer."""
    chars: list[_Char] = [char for char in page.chars if char["upright"]]
    found: list[tuple[float, _Item]] = []
    for table in page.find_tables():
        rows = [
            [join_lines(text for _, text, _ in _lines(_inside(chars, cell))) for cell in row.cells]
            for row in table.rows
        ]
        # A box around a heading is also found as a table. Its text is read as lines.
        if len(rows) > 1 and len(rows[0]) > 1:
            found.append((table.bbox[1], rows))
            left, top, right, bottom = table.bbox
            chars = [char for char in chars if not _is_inside(char, (left, top, right, bottom))]
    for top, text, bold in _lines(chars):
        if not _PAGE_FURNITURE.match(text):
            found.append((top, (text, bold)))
    for _, item in sorted(found, key=lambda entry: entry[0]):
        yield item


def _inside(chars: list[_Char], cell: tuple[float, float, float, float] | None) -> list[_Char]:
    return [char for char in chars if _is_inside(char, cell)] if cell else []


def _is_inside(char: _Char, box: tuple[float, float, float, float]) -> bool:
    left, top, right, bottom = box
    x, y = (char["x0"] + char["x1"]) / 2, (char["top"] + char["bottom"]) / 2
    return bool(left <= x <= right and top <= y <= bottom)


def _lines(chars: list[_Char]) -> list[tuple[float, str, bool]]:
    """Top, text and boldness of each line, with subscripts put back in their place."""
    rows: list[tuple[float, float, list[_Char]]] = []  # baseline from the top, size, characters
    for char in sorted(chars, key=lambda item: -item["matrix"][5]):
        depth, size = -float(char["matrix"][5]), float(char["size"])
        if rows:
            baseline, main_size, members = rows[-1]
            # A subscript is written less than a line lower: "V" and then "MO" gives "VMO".
            if depth - baseline < 0.6 * main_size:
                members.append(char)
                rows[-1] = (baseline, max(main_size, size), members)
                continue
        rows.append((depth, size, [char]))
    lines = []
    for _, size, members in rows:
        members.sort(key=lambda item: item["x0"])
        text = ""
        end = None
        for char in members:
            if end is not None and char["x0"] - end > 0.25 * size:
                text += " "
            text += "•" if char["text"] == _BULLET_CODE else char["text"]
            end = char["x1"]
        text = " ".join(text.split())
        if text:
            letters = [char for char in members if char["text"].strip()]
            bold = all("bold" in char["fontname"].lower() for char in letters)
            lines.append((min(char["top"] for char in members), text, bold))
    return lines
