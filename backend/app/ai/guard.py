"""Checks generated resume text against its source, so nothing new is claimed."""

import re

from app.nlp import education
from app.nlp.schema import ResumeData
from app.nlp.skills import match_line

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_PROPER = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-zA-Z&]+(?:\s+[A-Z][a-zA-Z&]+)*")


def source_text(data: ResumeData) -> str:
    parts = [data.headline, data.summary, data.full_name, data.location]
    for role in data.experience:
        parts += [role.title, role.company, role.start, role.end, *role.highlights]
    for school in data.education:
        parts += [school.degree, school.field, school.institution, school.year, school.level]
    for project in data.projects:
        parts += [project.name, project.description, *project.highlights, *project.technologies]
    parts += [f"{c.name} {c.issuer or ''} {c.year or ''}" for c in data.certifications]
    parts += [s.name for s in data.skills]
    parts += [lang.name for lang in data.languages]
    return "\n".join(p for p in parts if p)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def _skills(text: str) -> set[str]:
    return {name for line in text.split("\n") for name, _ in match_line(line, in_skill_section=False)}


def invented_claims(generated: str, source: str, *, allowed_numbers: set[str] = frozenset()) -> list[str]:
    """Facts in `generated` that `source` does not contain. Empty means it is safe to show."""
    problems = [f"number {n}" for n in sorted(_numbers(generated) - _numbers(source) - allowed_numbers)]
    problems += [f"skill {s}" for s in sorted(_skills(generated) - _skills(source))]
    degree = education.degree_in(generated)
    if degree and not any(
        (found := education.degree_in(line)) and found[0] == degree[0] for line in source.split("\n")
    ):
        problems.append(f"degree level {degree[0]}")
    lowered = source.lower()
    for name in _PROPER.findall(generated):
        if len(name) > 3 and not all(word.lower() in lowered for word in name.split()):
            problems.append(f"name {name}")
    return problems
