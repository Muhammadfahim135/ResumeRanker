"""A small report model with PDF, CSV and Excel renderers, so every report has all three formats."""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from html import escape

from app.nlp.resources import pandas

PDF, CSV = "application/pdf", "text/csv; charset=utf-8"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MEDIA_TYPES = {"pdf": PDF, "csv": CSV, "xlsx": XLSX}
GREEN, INK, MUTED, LINE, TINT = "#0B6B4F", "#14201B", "#5B6B64", "#DDE5E1", "#F3F7F5"
DISCLAIMER = ("Scores measure how closely a resume matches a job description with the weights shown. They are not a "
              "measure of a person's ability or worth. Automatic extraction can be wrong, so check important details "
              "against the original resume. Hiring decisions are made by people.")


@dataclass
class Table:
    title: str
    columns: list[str]
    rows: list[list]
    widths: list[float] | None = None  # relative, for PDF
    note: str | None = None
    not_printed: tuple[str, ...] = ()  # columns left out of the PDF, where space is short


@dataclass
class Report:
    title: str
    subtitle: str = ""
    facts: list[tuple[str, str]] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    landscape: bool = False

    def render(self, kind: str) -> bytes:
        return {"pdf": to_pdf, "csv": to_csv, "xlsx": to_xlsx}[kind](self)


def safe_cell(value):
    """Stop spreadsheet programs from running text that starts like a formula."""
    if isinstance(value, str) and value and (value[0] in "=+-@\t\r" and not re.fullmatch(r"[+-]?[\d.,]+%?", value)):
        return "'" + value
    return value


def _frame(table: Table):
    pd = pandas()
    return pd.DataFrame([[safe_cell(v) for v in row] for row in table.rows], columns=table.columns, dtype=object)


def to_csv(report: Report) -> bytes:
    """One table is a plain CSV; several are separated by a blank line and a heading."""
    buffer = io.StringIO()
    single = len(report.tables) == 1
    for i, table in enumerate(report.tables):
        if not single:
            if i:
                buffer.write("\r\n")
            csv.writer(buffer).writerow([safe_cell(table.title)])
        _frame(table).to_csv(buffer, index=False, lineterminator="\r\n")
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")  # the mark makes Excel read UTF-8


def to_xlsx(report: Report) -> bytes:
    pd = pandas()
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    buffer = io.BytesIO()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=GREEN[1:])
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        about = [["Report", report.title], ["About", report.subtitle], *map(list, report.facts),
                 ["Created", datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")],
                 *(["Summary", p] for p in report.paragraphs), ["Please note", DISCLAIMER]]
        sheets = [("Overview", pd.DataFrame([[safe_cell(v) for v in row] for row in about], columns=["Item", "Detail"]))]
        used = {"overview"}
        for table in report.tables:
            name = re.sub(r"[\[\]:*?/\\]", " ", table.title)[:28].strip() or "Table"
            while name.lower() in used:
                name = f"{name[:26]} {len(used)}"
            used.add(name.lower())
            sheets.append((name, _frame(table)))
        for name, frame in sheets:
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            for cell in sheet[1]:
                cell.font, cell.fill = head_font, head_fill
            for i, column in enumerate(frame.columns, 1):
                longest = max([len(str(column)), *(len(str(v)) for v in frame.iloc[:, i - 1] if v is not None)])
                sheet.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 60)
            for row in sheet.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    return buffer.getvalue()


@lru_cache
def _fonts() -> tuple[str, str]:
    """Noto Sans covers Latin, Greek and Cyrillic names; Helvetica only covers Western European."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    try:
        import pymupdf_fonts

        for name, key in (("Report", "notos"), ("Report-Bold", "notosbo")):
            pdfmetrics.registerFont(TTFont(name, io.BytesIO(pymupdf_fonts.myfont(key))))
        pdfmetrics.registerFontFamily("Report", normal="Report", bold="Report-Bold", italic="Report",
                                      boldItalic="Report-Bold")
        return "Report", "Report-Bold"
    except ImportError:
        return "Helvetica", "Helvetica-Bold"


def _widths(relative: list[float], needed: list[float], total: float) -> list[float]:
    """Share out the width as asked, giving columns that need more their minimum first."""
    needed = [min(n, total / 3) for n in needed]
    if sum(needed) >= total:
        return [total * n / sum(needed) for n in needed]
    fixed: set[int] = set()
    while True:
        free = [i for i in range(len(relative)) if i not in fixed]
        space = total - sum(needed[i] for i in fixed)
        share = {i: space * relative[i] / sum(relative[j] for j in free) for i in free}
        short = {i for i in free if share[i] < needed[i]}
        if not short:
            return [needed[i] if i in fixed else share[i] for i in range(len(relative))]
        fixed |= short


def to_pdf(report: Report) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, TableStyle
    from reportlab.platypus import Table as PdfTable

    regular, bold = _fonts()
    size = landscape(A4) if report.landscape else A4
    buffer = io.BytesIO()
    margin = 16 * mm
    document = SimpleDocTemplate(buffer, pagesize=size, leftMargin=margin, rightMargin=margin, topMargin=16 * mm,
                                 bottomMargin=18 * mm, title=report.title, author="ResumeRanker")
    width = size[0] - 2 * margin - 12  # the page frame keeps 6 points free on each side

    def style(name: str, **options) -> ParagraphStyle:
        base = {"fontName": regular, "fontSize": 9, "leading": 12.5, "textColor": colors.HexColor(INK)}
        return ParagraphStyle(name, **{**base, **options})

    title = style("title", fontName=bold, fontSize=18, leading=23)
    muted = style("muted", textColor=colors.HexColor(MUTED), spaceAfter=4)
    heading = style("heading", fontName=bold, fontSize=11.5, leading=15, spaceBefore=12, spaceAfter=5)
    body, cell = style("body", spaceAfter=5), style("cell", fontSize=8, leading=10.5)
    head = style("head", fontName=bold, fontSize=8, leading=10.5, textColor=colors.HexColor(GREEN))
    small = style("small", fontSize=7.5, leading=10, textColor=colors.HexColor(MUTED), spaceBefore=12)

    def text(value) -> str:
        return escape("" if value is None else str(value)).replace("\n", "<br/>")

    story = [Paragraph(text(report.title), title), Paragraph(text(report.subtitle), muted), Spacer(1, 4)]
    if report.facts:
        cells = [[Paragraph(text(label), muted), Paragraph(text(value), cell)] for label, value in report.facts]
        half = (len(cells) + 1) // 2
        pairs = [cells[i] + (cells[i + half] if i + half < len(cells) else ["", ""]) for i in range(half)]
        facts = PdfTable(pairs, colWidths=[width * 0.16, width * 0.34] * 2)
        facts.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        story.append(facts)
    story += [Paragraph(text(p), body) for p in report.paragraphs]
    for table in report.tables:
        story.append(Paragraph(text(table.title), heading))
        if not table.rows:
            story.append(Paragraph("Nothing to show.", muted))
            continue
        shown = [i for i, c in enumerate(table.columns) if c not in table.not_printed]
        columns, rows = [table.columns[i] for i in shown], [[row[i] for i in shown] for row in table.rows]
        relative = [(table.widths or [1] * len(table.columns))[i] for i in shown]
        # No column is narrower than its longest word, so words are not split.
        needed = [12.5 + max(stringWidth(word, font, 8) for font, value in ((bold, c), *((regular, r[i]) for r in rows))
                             for word in ["", *str(value).split()]) for i, c in enumerate(columns)]
        grid = PdfTable([[Paragraph(text(c), head) for c in columns], *([Paragraph(text(v), cell) for v in row] for row in rows)],
                        colWidths=_widths(relative, needed, width), repeatRows=1)
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TINT)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor(LINE)),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(grid)
        if table.note:
            story.append(Paragraph(text(table.note), muted))
    story.append(Paragraph(text(DISCLAIMER), small))
    stamp = datetime.now(UTC).strftime("%d %b %Y, %H:%M UTC")

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(margin, 10 * mm, f"ResumeRanker  |  {stamp}  |  Confidential")
        canvas.drawRightString(size[0] - margin, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
