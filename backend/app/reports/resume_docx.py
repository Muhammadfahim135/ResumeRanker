"""Renders structured resume data as a clean, single-column Word document."""

import io

import docx
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.shared import Cm, Pt, RGBColor

from app.nlp.schema import ResumeData

_GREEN = RGBColor(0x0B, 0x6B, 0x4F)


def _period(role) -> str:
    end = "Present" if role.is_current else role.end
    return " - ".join(p for p in (role.start, end) if p)


def resume_to_docx(data: ResumeData) -> bytes:
    document = docx.Document()
    section = document.sections[0]
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(1.8)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(10.5)
    normal.paragraph_format.space_after = Pt(3)

    def heading(text: str) -> None:
        paragraph = document.add_heading(text, level=1)
        paragraph.paragraph_format.space_before = Pt(10)
        for run in paragraph.runs:
            run.font.size, run.font.color.rgb, run.font.name = Pt(12), _GREEN, "Calibri"

    def entry(left: str, right: str = "") -> None:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(17), WD_TAB_ALIGNMENT.RIGHT)
        paragraph.add_run(left).bold = True
        if right:
            paragraph.add_run(f"\t{right}")

    def bullets(items: list[str]) -> None:
        for item in items:
            document.add_paragraph(item, style="List Bullet")

    name = document.add_paragraph().add_run(data.full_name or "Resume")
    name.bold, name.font.size = True, Pt(20)
    if data.headline:
        document.add_paragraph(data.headline)
    contact = [data.email, data.phone, data.location, *data.links]
    document.add_paragraph("  |  ".join(c for c in contact if c))
    if data.summary:
        heading("Summary")
        document.add_paragraph(data.summary)
    if data.experience:
        heading("Experience")
        for role in data.experience:
            entry(", ".join(p for p in (role.title, role.company) if p) or "Role", _period(role))
            bullets(role.highlights)
    if data.projects:
        heading("Projects")
        for project in data.projects:
            entry(project.name)
            if project.description:
                document.add_paragraph(project.description)
            bullets(project.highlights)
    if data.education:
        heading("Education")
        for school in data.education:
            entry(", ".join(p for p in (school.degree, school.institution) if p) or "Education", school.year or "")
    if data.skills:
        heading("Skills")
        document.add_paragraph(", ".join(s.name for s in data.skills))
    if data.certifications:
        heading("Certifications")
        bullets([", ".join(p for p in (c.name, c.issuer, c.year) if p) for c in data.certifications])
    if data.languages:
        heading("Languages")
        document.add_paragraph(", ".join(
            f"{lang.name} ({lang.level})" if lang.level else lang.name for lang in data.languages))
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
