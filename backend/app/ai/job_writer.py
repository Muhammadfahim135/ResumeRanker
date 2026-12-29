"""Job description generator with a built-in engine and an optional LLM."""

import re
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.provider import try_llm
from app.nlp.skills import normalise_skill, skill_info


class JobBrief(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    department: str | None = Field(None, max_length=160)
    location: str | None = Field(None, max_length=160)
    experience_level: Literal["intern", "entry", "mid", "senior", "lead"] | None = None
    required_skills: list[str] = Field(default_factory=list, max_length=40)
    preferred_skills: list[str] = Field(default_factory=list, max_length=40)
    education_level: str = "none"
    education_fields: list[str] = Field(default_factory=list, max_length=10)
    responsibilities: list[str] = Field(default_factory=list, max_length=30)
    company_context: str | None = Field(None, max_length=1000)


class JobDraft(BaseModel):
    description: str
    responsibilities: list[str]
    required_qualifications: list[str]
    preferred_qualifications: list[str]
    technical_requirements: list[str]
    experience_expectations: str


LEVELS = {
    "intern": ("intern", 0, "No professional experience is needed; coursework or personal projects count."),
    "entry": ("entry-level", 0, "Up to 2 years of experience, including internships and projects."),
    "mid": ("mid-level", 3, "Around 3 years of relevant experience, working independently on most tasks."),
    "senior": ("senior", 5, "5 or more years of relevant experience, including guiding others and owning outcomes."),
    "lead": ("lead", 7, "7 or more years of relevant experience, including leading a team or a major area."),
}
_NO_LEVEL = ("", 0, "")  # nothing is assumed about experience when no level was given
_EDUCATION = {"high_school": "High school diploma or equivalent", "diploma": "Diploma or associate degree",
              "bachelor": "Bachelor's degree", "master": "Master's degree", "doctorate": "Doctorate"}
# Typical duties by skill category, offered as clearly marked suggestions.
_DUTIES = {
    "Programming Languages": "Write clear, tested and maintainable code in {skills}",
    "Frontend": "Build responsive and accessible user interfaces with {skills}",
    "Backend": "Design, build and maintain services and APIs using {skills}",
    "Mobile": "Develop and release mobile applications with {skills}",
    "Databases": "Model data and write efficient queries in {skills}",
    "Cloud": "Run and monitor workloads on {skills}",
    "DevOps": "Automate builds, tests and deployments with {skills}",
    "Data Engineering": "Build reliable data pipelines with {skills}",
    "Data Analysis": "Turn data into clear reports and recommendations using {skills}",
    "AI & Machine Learning": "Develop, evaluate and improve models using {skills}",
    "Testing & QA": "Plan and carry out testing with {skills}",
    "Security": "Assess risks and respond to issues using {skills}",
    "Networking & Systems": "Maintain and support systems, including {skills}",
    "Design": "Create and refine designs using {skills}",
    "Marketing": "Plan, run and measure campaigns covering {skills}",
    "Sales & Customer": "Build lasting customer relationships through {skills}",
    "Finance & Accounting": "Prepare accurate financial work covering {skills}",
    "Human Resources": "Support employees and managers across {skills}",
    "Operations & Project Management": "Plan and deliver work using {skills}",
    "Healthcare": "Provide safe, well-documented care, including {skills}",
    "Education": "Plan and deliver learning through {skills}",
}
_GENERAL = {
    "junior": "Learn from experienced colleagues and ask for feedback on your work",
    "mid": "Work with colleagues across teams to agree on priorities and deliver on time",
    "senior": "Mentor colleagues and set a high standard through reviews and example",
}
_EXCLUSIVE = {
    "ninja": "expert", "rockstar": "skilled", "rock star": "skilled", "guru": "specialist",
    "young": "remove it", "youthful": "remove it", "energetic": "motivated",
    "digital native": "comfortable with digital tools", "recent graduate": "entry-level",
    "native speaker": "fluent speaker", "native english": "fluent English", "manpower": "workforce",
    "chairman": "chairperson", "salesman": "salesperson", "salesmen": "salespeople",
    "he ": "they", "his ": "their", "she ": "they", "her ": "their", "aggressive": "ambitious",
    "dominant": "leading", "able-bodied": "able to perform the tasks", "handsome": "remove it",
    "mature": "experienced", "guys": "team",
}


def inclusive_language(text: str) -> list[dict]:
    """Words that can discourage applicants, with neutral alternatives."""
    return [{"term": term.strip(), "suggestion": better} for term, better in _EXCLUSIVE.items()
            if re.search(rf"\b{re.escape(term.strip())}\b", text, re.IGNORECASE)]


def _list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _sentence(text: str) -> str:
    text = text.strip(" .•-")
    return text[:1].upper() + text[1:]


def built_in_draft(brief: JobBrief) -> JobDraft:
    level, years, expectations = LEVELS.get(brief.experience_level, _NO_LEVEL)
    required = [normalise_skill(s) for s in brief.required_skills]
    preferred = [normalise_skill(s) for s in brief.preferred_skills]
    by_category: dict[str, list[str]] = defaultdict(list)
    for name in required:
        by_category[skill_info(name)[0]].append(name)

    role = brief.title if level in brief.title.lower() else f"{level} {brief.title}"
    article = "an" if role[0].lower() in "aeiou" else "a"
    where = f" in our {brief.department} team" if brief.department else ""
    place = f" based in {brief.location}" if brief.location and brief.location.lower() != "remote" else (
        " working remotely" if brief.location else "")
    paragraphs = [f"We are looking for {article} {role}{where}{place}."]
    if brief.company_context:
        paragraphs.append(brief.company_context.strip())
    technical = [s for s in required if skill_info(s)[1] == "technical"]
    if technical:
        paragraphs.append(f"You will use {_list(technical[:4])} to do this work well.")
    if brief.responsibilities:
        first = _sentence(brief.responsibilities[0])
        paragraphs.append(f"A core part of the role is to {first[:1].lower() + first[1:]}.")

    duties = [_sentence(r) for r in brief.responsibilities if r.strip()]
    for category, names in by_category.items():
        if len(duties) >= 7:
            break
        if category in _DUTIES:
            duties.append(_DUTIES[category].format(skills=_list(names[:3])))
    group = "mid" if not level else "junior" if years == 0 else "senior" if years >= 5 else "mid"
    duties.append(_GENERAL[group])

    qualifications = [f"Working knowledge of {_list(names)}" for category, names in by_category.items()
                      if category not in ("Soft Skills", "Other")]
    if by_category.get("Other"):
        qualifications.append(f"Experience with {_list(by_category['Other'])}")
    if years:
        qualifications.insert(0, f"{years}+ years of relevant experience")
    if brief.education_level in _EDUCATION:
        fields = f" in {_list(brief.education_fields)} or a related field" if brief.education_fields else ""
        qualifications.append(f"{_EDUCATION[brief.education_level]}{fields}, or equivalent practical experience")
    if by_category.get("Soft Skills"):
        qualifications.append(f"Strengths in {_list([s.lower() for s in by_category['Soft Skills']])}")
    return JobDraft(
        description=" ".join(paragraphs),
        responsibilities=list(dict.fromkeys(duties)),
        required_qualifications=qualifications,
        preferred_qualifications=[f"Experience with {name}" for name in preferred],
        technical_requirements=[f"{category}: {', '.join(names)}" for category, names in by_category.items()
                                if category != "Soft Skills"],
        experience_expectations=expectations,
    )


def generate_job(brief: JobBrief) -> dict:
    draft = built_in_draft(brief)
    outcome = try_llm(
        "job description",
        "Write a job advert from this brief. Use inclusive, plain language. Do not add skills, "
        "benefits, salary or company facts that are not in the brief. Keep the required and preferred "
        "skills exactly as given.",
        brief.model_dump(), JobDraft,
    )
    if outcome.value:
        draft = outcome.value
    given = {_sentence(r).lower() for r in brief.responsibilities}
    full_text = " ".join((brief.title, draft.description, *draft.responsibilities,
                          *draft.required_qualifications, *draft.preferred_qualifications))
    return {
        **draft.model_dump(),
        "min_years": LEVELS.get(brief.experience_level, _NO_LEVEL)[1],
        "required_skills": [normalise_skill(s) for s in brief.required_skills],
        "preferred_skills": [normalise_skill(s) for s in brief.preferred_skills],
        # Lines the recruiter did not write, so the UI can mark them for review.
        "added_responsibilities": [r for r in draft.responsibilities if r.lower() not in given],
        "language_notes": inclusive_language(full_text),
        "engine": outcome.engine, "notice": outcome.notice,
    }
