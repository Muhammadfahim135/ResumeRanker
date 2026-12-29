"""Splits resume text into sections by recognising headings."""

import re

HEADINGS: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary", "professional summary", "career summary", "executive summary", "profile",
        "professional profile", "about", "about me", "objective", "career objective",
        "personal statement", "career profile", "overview", "summary of qualifications",
    ),
    "experience": (
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "career history", "relevant experience",
        "professional background", "internships", "internship", "internship experience",
        "work", "industry experience", "teaching experience", "clinical experience",
    ),
    "education": (
        "education", "academic background", "educational background", "academic qualifications",
        "education and training", "qualifications", "academics", "academic history",
        "educational qualifications", "education & qualifications",
    ),
    "skills": (
        "skills", "technical skills", "key skills", "core skills", "core competencies",
        "competencies", "skills & tools", "skills and tools", "technologies", "tech stack",
        "technical expertise", "areas of expertise", "expertise", "professional skills",
        "skills summary", "tools", "tools and technologies", "tools & technologies",
        "technical proficiencies", "soft skills", "skills and expertise", "technical summary",
        "skills & expertise", "relevant skills", "additional skills", "skill set", "skillset",
        "computer skills", "it skills", "interpersonal skills", "skills & abilities",
        "skills and abilities", "core strengths",
    ),
    "certifications": (
        "certifications", "certificates", "certification", "licenses", "licenses & certifications",
        "licenses and certifications", "certifications & licenses", "professional certifications",
        "courses", "training", "courses and certifications", "certifications and training",
        "courses & certifications", "professional development", "certifications & training",
    ),
    "projects": (
        "projects", "personal projects", "academic projects", "key projects", "selected projects",
        "project experience", "notable projects", "side projects", "portfolio",
        "projects & open source", "university projects", "final year project", "open source",
    ),
    "languages": ("languages", "language skills", "language proficiency", "spoken languages"),
    "achievements": (
        "achievements", "awards", "honors", "honours", "awards and honors", "accomplishments",
        "awards & achievements", "honors & awards", "key achievements", "awards and achievements",
    ),
    "publications": ("publications", "research", "research publications", "papers"),
    "volunteering": (
        "volunteering", "volunteer experience", "volunteer work", "community involvement",
        "extracurricular activities", "activities", "leadership and activities",
    ),
    "interests": ("interests", "hobbies", "hobbies and interests", "hobbies & interests",
                  "personal interests"),
    "personal": ("personal details", "personal information", "personal data", "bio data",
                 "personal particulars"),
    "contact": ("contact", "contact information", "contact details", "contact me"),
    "references": ("references", "referees"),
}
_LOOKUP = {name: section for section, names in HEADINGS.items() for name in names}


def heading_of(line: str) -> str | None:
    """The section a line introduces, or None when it is ordinary text."""
    text = line.strip()
    if not text or len(text) > 48 or text.startswith("•"):
        return None
    # "S K I L L S" -> "SKILLS"
    if re.fullmatch(r"(?:\w ){3,}\w", text):
        text = text.replace(" ", "")
    # "=== SKILLS ===", "2. Skills:", "Skills (technical)" -> "skills"
    text = re.sub(r"\s*\([^)]*\)\W*$", "", text)
    text = re.sub(r"^[\W\d_]+|[\W_]+$", "", text).lower()
    text = re.sub(r"\s+", " ", text)
    if text in _LOOKUP:
        return _LOOKUP[text]
    # "Experience & Projects" belongs to the first of the two, if both are headings by themselves.
    parts = [part.strip() for part in re.split(r"\s*[&/+]\s*|\s+and\s+", text)]
    return _LOOKUP[parts[0]] if len(parts) > 1 and all(part in _LOOKUP for part in parts) else None


def _inline_heading(line: str) -> tuple[str, str] | None:
    """Handles "Languages: English, French" on one line."""
    name, colon, rest = line.partition(":")
    if not colon or not rest.strip() or len(name) > 32:
        return None
    section = heading_of(name)
    # Inside a skills section "Tools: Git, Jira" is a sub-list, not a new section.
    return (section, rest.strip()) if section in ("languages", "summary", "certifications") else None


def split_sections(text: str) -> dict[str, str]:
    """Map section -> text. Text above the first heading is "header". Repeated sections join."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.split("\n"):
        section = heading_of(line)
        if section:
            current = section
            sections.setdefault(current, [])
            continue
        inline = _inline_heading(line)
        if inline:
            current = inline[0]
            sections.setdefault(current, []).append(inline[1])
            continue
        sections[current].append(line)
    return {name: "\n".join(lines).strip() for name, lines in sections.items() if any(lines)}
