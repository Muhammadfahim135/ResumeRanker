"""Writes the sample resumes and job descriptions to sample_data/.

    python -m scripts.make_samples
"""

import io
import json
import re
from pathlib import Path

import docx
import pymupdf
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    FrameBreak,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from scripts.sample_people import JOBS, PEOPLE

OUT = Path(__file__).resolve().parents[2] / "sample_data"
NAME = ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=20, leading=24)
ROLE = ParagraphStyle("role", fontName="Helvetica", fontSize=11.5, leading=16, textColor="#444444")
HEAD = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=11, leading=15, spaceBefore=9, spaceAfter=3)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.6, leading=13)
BOLD = ParagraphStyle("bold", parent=BODY, fontName="Helvetica-Bold")
RIGHT = ParagraphStyle("right", parent=BODY, alignment=2)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=11, bulletIndent=2)


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;")


def _row(left: str, right: str, width: float) -> Table:
    table = Table([[Paragraph(left, BOLD), Paragraph(right, RIGHT)]], colWidths=[width * 0.7, width * 0.3])
    table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return table


def _main_sections(person: dict, width: float, heading=lambda t: t.upper()) -> list:
    flow = []
    if person["summary"]:
        flow += [Paragraph(heading("Professional Summary"), HEAD), Paragraph(esc(person["summary"]), BODY)]
    flow.append(Paragraph(heading("Work Experience"), HEAD))
    for title, company, period, bullets in person["experience"]:
        flow.append(_row(esc(f"{title}, {company}"), esc(period), width))
        flow += [Paragraph(esc(b), BULLET, bulletText="•") for b in bullets]
    if person["projects"]:
        flow.append(Paragraph(heading("Projects"), HEAD))
        for name, about, bullets in person["projects"]:
            flow.append(Paragraph(f"<b>{esc(name)}</b> - {esc(about)}", BODY))
            flow += [Paragraph(esc(b), BULLET, bulletText="•") for b in bullets]
    return flow


def _side_sections(person: dict, *, stacked: bool, heading=lambda t: t.upper()) -> list:
    flow = []
    if person["education"]:
        flow.append(Paragraph(heading("Education"), HEAD))
        for degree, school, year in person["education"]:
            if stacked:
                flow += [Paragraph(esc(degree), BOLD), Paragraph(esc(school), BODY), Paragraph(year, BODY)]
            else:
                flow.append(Paragraph(f"<b>{esc(degree)}</b>, {esc(school)}, {year}", BODY))
    flow.append(Paragraph(heading("Skills"), HEAD))
    if stacked:
        flow += [Paragraph(esc(s.strip()), BODY) for s in person["skills"].split(",")]
    else:
        flow.append(Paragraph(esc(person["skills"]), BODY))
    if person["certifications"]:
        flow.append(Paragraph(heading("Certifications"), HEAD))
        flow += [Paragraph(esc(c), BULLET, bulletText="•") for c in person["certifications"]]
    if person["languages"]:
        flow += [Paragraph(heading("Languages"), HEAD), Paragraph(esc(person["languages"]), BODY)]
    return flow


def single_column(person: dict) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, margins=0, leftMargin=18 * mm, rightMargin=18 * mm,
                                 topMargin=16 * mm, bottomMargin=16 * mm, title=person["name"], invariant=1)
    flow = [Paragraph(esc(person["name"]), NAME), Paragraph(esc(person["title"]), ROLE),
            Paragraph(esc(" | ".join(person["contact"])), BODY)]
    flow += _main_sections(person, document.width) + _side_sections(person, stacked=False)
    document.build(flow)
    return buffer.getvalue()


def two_column(person: dict) -> bytes:
    buffer = io.BytesIO()
    width, height = A4
    side, gap, margin = 55 * mm, 8 * mm, 15 * mm
    main = width - side - gap - 2 * margin
    top = 26 * mm
    frames = [
        Frame(margin, height - margin - top, width - 2 * margin, top, 0, 0, 0, 0),
        Frame(margin, margin, side, height - 2 * margin - top, 0, 0, 0, 0),
        Frame(margin + side + gap, margin, main, height - 2 * margin - top, 0, 0, 0, 0),
    ]
    document = BaseDocTemplate(buffer, pagesize=A4, title=person["name"], invariant=1)
    document.addPageTemplates(PageTemplate(frames=frames))
    plain = str.title
    flow = [Paragraph(esc(person["name"]), NAME), Paragraph(esc(person["title"]), ROLE), FrameBreak(),
            Paragraph("Contact", HEAD), *[Paragraph(esc(c), BODY) for c in person["contact"]],
            *_side_sections(person, stacked=True, heading=plain), FrameBreak(),
            *_main_sections(person, main, heading=plain), Spacer(1, 1)]
    document.build(flow)
    return buffer.getvalue()


def scanned(person: dict) -> bytes:
    """Renders the page to an image, so the PDF holds no text at all."""
    source = pymupdf.open(stream=single_column(person), filetype="pdf")
    output = pymupdf.open()
    for page in source:
        image = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY).tobytes("jpeg", jpg_quality=80)
        output.new_page(width=page.rect.width, height=page.rect.height).insert_image(page.rect, stream=image)
    return output.tobytes(garbage=4, deflate=True, no_new_id=True)


def word(person: dict) -> bytes:
    document = docx.Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(10.5)
    document.add_heading(person["name"], level=0)
    document.add_paragraph(person["title"])
    document.add_paragraph("  |  ".join(person["contact"]))

    def section(title: str) -> None:
        document.add_heading(title, level=1)

    if person["summary"]:
        section("Summary")
        document.add_paragraph(person["summary"])
    section("Employment History")
    for title, company, period, bullets in person["experience"]:
        document.add_paragraph().add_run(title).bold = True
        document.add_paragraph(f"{company}\t{period}")
        for bullet in bullets:
            document.add_paragraph(bullet, style="List Bullet")
    if person["projects"]:
        section("Projects")
        for name, about, bullets in person["projects"]:
            document.add_paragraph(f"{name}: {about}")
            for bullet in bullets:
                document.add_paragraph(bullet, style="List Bullet")
    section("Education")
    for degree, school, year in person["education"]:
        document.add_paragraph(degree)
        document.add_paragraph(f"{school}, {year}")
    section("Technical Skills")
    skills = [s.strip() for s in person["skills"].split(",")]
    table = document.add_table(rows=0, cols=3)
    for i in range(0, len(skills), 3):
        cells = table.add_row().cells
        for j, skill in enumerate(skills[i: i + 3]):
            cells[j].text = skill
    if person["certifications"]:
        section("Certifications")
        for item in person["certifications"]:
            document.add_paragraph(item, style="List Bullet")
    if person["languages"]:
        section("Languages")
        document.add_paragraph(person["languages"])
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


RENDER = {"single": single_column, "two_column": two_column, "scanned": scanned, "docx": word}


def render(person: dict) -> bytes:
    return RENDER[person["layout"]](person)


def main() -> None:
    resumes = OUT / "resumes"
    resumes.mkdir(parents=True, exist_ok=True)
    for person in PEOPLE:
        (resumes / person["file"]).write_bytes(render(person))
    (OUT / "jobs.json").write_text(json.dumps(JOBS, indent=2) + "\n", encoding="utf-8", newline="\n")
    invalid = OUT / "invalid"
    invalid.mkdir(exist_ok=True)
    (invalid / "empty.pdf").write_bytes(b"")
    (invalid / "corrupted.pdf").write_bytes(render(PEOPLE[0])[:900])
    (invalid / "renamed_text_file.pdf").write_text("This is a text file with a PDF extension.\n")
    locked = pymupdf.open(stream=render(PEOPLE[0]), filetype="pdf")
    (invalid / "password_protected.pdf").write_bytes(
        locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="sample", owner_pw="sample"))
    print(f"Wrote {len(PEOPLE)} resumes, {len(JOBS)} jobs and 4 invalid files to {re.escape(OUT.name)}/")


if __name__ == "__main__":
    main()
