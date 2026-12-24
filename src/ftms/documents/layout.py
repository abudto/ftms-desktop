"""Shared look of the PDFs. Black on white, so they also read well when printed."""

from collections.abc import Iterable, Sequence
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus.doctemplate import BaseDocTemplate, PageTemplate
from reportlab.platypus.flowables import Flowable
from reportlab.platypus.frames import Frame
from reportlab.platypus.paragraph import Paragraph
from reportlab.platypus.tables import Table, TableStyle

PAGE_SIZES = {"A4": A4, "Letter": LETTER}
NOTICE = "Demonstration with synthetic data. Not for real flight operations."

_BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=12)
TEXT = _BASE
SMALL = ParagraphStyle("small", _BASE, fontSize=8, leading=10)
BOLD = ParagraphStyle("bold", _BASE, fontName="Helvetica-Bold")
LARGE = ParagraphStyle("large", BOLD, fontSize=12, leading=15)
TITLE = ParagraphStyle("title", BOLD, fontSize=15, leading=19, spaceAfter=4)
HEADING = ParagraphStyle(
    "heading", BOLD, fontSize=10.5, leading=13, spaceBefore=8, spaceAfter=3, keepWithNext=1
)

# The standard PDF fonts have no glyph for these.
_REPLACE = str.maketrans({"→": "to", "≤": "<=", "≥": ">=", "−": "-", "×": "x", "≈": "~"})


def paragraph(text: str, style: ParagraphStyle = TEXT) -> Paragraph:
    """Typed text as a paragraph. It is never read as markup."""
    printable = text.translate(_REPLACE).encode("cp1252", "replace").decode("cp1252")
    return Paragraph(escape(printable).replace("\n", "<br/>"), style)


def fields(rows: Iterable[tuple[str, str]], width: float, style: ParagraphStyle = TEXT) -> Table:
    """Names on the left, values on the right."""
    label = ParagraphStyle("label", style, fontName="Helvetica-Bold")
    cells = [[paragraph(name, label), paragraph(value, style)] for name, value in rows]
    table = Table(cells, colWidths=[width * 0.3, width * 0.7])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.grey),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def grid(
    heading: Sequence[str], rows: Iterable[Sequence[str]], widths: Sequence[float], width: float
) -> Table:
    """A table with borders. The heading is repeated on every page."""
    bold = ParagraphStyle("gridhead", SMALL, fontName="Helvetica-Bold")
    cells = [[paragraph(text, bold) for text in heading]]
    cells += [[paragraph(text, SMALL) for text in row] for row in rows]
    total = sum(widths)
    table = Table(cells, colWidths=[width * part / total for part in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.9, 0.9, 0.9)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def page_template(
    name: str, page_size: tuple[float, float], margin_mm: float, left: str, right: str
) -> PageTemplate:
    """A page with a heading line, the notice and the page number."""
    page_width, page_height = page_size
    margin = margin_mm * mm
    header = 7 * mm

    def draw(canvas: Canvas, document: BaseDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 8.5)
        top = page_height - margin
        canvas.drawString(margin, top, _plain(left))
        canvas.drawRightString(page_width - margin, top, _plain(right))
        canvas.setLineWidth(0.8)
        canvas.line(margin, top - 2 * mm, page_width - margin, top - 2 * mm)
        canvas.setFont("Helvetica", 6.5)
        canvas.drawString(margin, margin - 3 * mm, NOTICE)
        canvas.drawRightString(page_width - margin, margin - 3 * mm, f"Page {document.page}")
        canvas.restoreState()

    frame = Frame(
        margin,
        margin,
        page_width - 2 * margin,
        page_height - 2 * margin - header + 3 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    return PageTemplate(name, [frame], onPage=draw, pagesize=page_size)


def write(path: Path, title: str, templates: Sequence[PageTemplate], story: list[Flowable]) -> None:
    document = BaseDocTemplate(
        str(path), pagesize=templates[0].pagesize, title=title, author="FTMS", creator="FTMS"
    )
    document.addPageTemplates(list(templates))
    document.build(story)


def content_width(page_size: tuple[float, float], margin_mm: float) -> float:
    return page_size[0] - 2 * margin_mm * float(mm)


def _plain(text: str) -> str:
    return text.translate(_REPLACE).encode("cp1252", "replace").decode("cp1252")
