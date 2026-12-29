"""Structured resume data. This is what the parser produces, what recruiters correct, and what is
stored in `resume_versions.data`."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}(-(0[1-9]|1[0-2]))?$")]


class SkillItem(BaseModel):
    name: Short
    category: str = "Other"
    kind: Literal["technical", "soft"] = "technical"
    confidence: float = Field(1.0, ge=0, le=1)
    sections: list[str] = []
    evidence: str | None = None


class ExperienceItem(BaseModel):
    title: Short | None = None
    company: Short | None = None
    start: YearMonth | None = None
    end: YearMonth | None = None
    is_current: bool = False
    highlights: list[Text] = Field(default_factory=list, max_length=60)


class EducationItem(BaseModel):
    degree: Short | None = None
    level: Literal["none", "high_school", "diploma", "bachelor", "master", "doctorate"] = "none"
    field: Short | None = None
    institution: Short | None = None
    year: Annotated[str, StringConstraints(pattern=r"^\d{4}$")] | None = None


class CertificationItem(BaseModel):
    name: Short
    issuer: Short | None = None
    year: Annotated[str, StringConstraints(pattern=r"^\d{4}$")] | None = None


class ProjectItem(BaseModel):
    name: Short
    description: Text = ""
    highlights: list[Text] = Field(default_factory=list, max_length=40)
    technologies: list[Short] = []


class LanguageItem(BaseModel):
    name: Short
    level: Short | None = None


class FieldConfidence(BaseModel):
    score: float = Field(ge=0, le=1)
    reason: str


class ResumeData(BaseModel):
    # Checked when a field is set as well, so nothing can be stored that could not be read back.
    model_config = ConfigDict(validate_assignment=True)

    full_name: Short | None = None
    email: Short | None = None
    phone: Short | None = None
    location: Short | None = None
    links: list[Short] = Field(default_factory=list, max_length=20)
    headline: Short | None = None
    summary: Text | None = None
    skills: list[SkillItem] = Field(default_factory=list, max_length=200)
    experience: list[ExperienceItem] = Field(default_factory=list, max_length=60)
    education: list[EducationItem] = Field(default_factory=list, max_length=30)
    certifications: list[CertificationItem] = Field(default_factory=list, max_length=60)
    projects: list[ProjectItem] = Field(default_factory=list, max_length=60)
    languages: list[LanguageItem] = Field(default_factory=list, max_length=30)
    sections_found: list[str] = []
    missing: list[str] = []
    confidence: dict[str, FieldConfidence] = {}

    @field_validator("links", mode="before")
    @classmethod
    def _usable_links(cls, value):
        """Tracking links can be thousands of characters long. Cut short they would not work."""
        return [v for v in value if len(str(v)) <= 300][:20] if isinstance(value, list) else value
