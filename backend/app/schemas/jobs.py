import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.enums import EducationLevel, JobStatus, SkillImportance
from app.schemas.common import Line, OptionalLine
from app.services.platform import Weights

SkillName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Statement = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


class JobIn(BaseModel):
    title: Line
    department: OptionalLine = None
    location: OptionalLine = None
    employment_type: Literal["full_time", "part_time", "contract", "internship", "temporary"] | None = None
    experience_level: Literal["intern", "entry", "mid", "senior", "lead"] | None = None
    min_years: float = Field(0, ge=0, le=40)
    max_years: float | None = Field(None, ge=0, le=50)
    education_level: EducationLevel = EducationLevel.NONE
    education_fields: list[SkillName] = Field(default_factory=list, max_length=10)
    description: str = Field(min_length=20, max_length=20000)
    responsibilities: list[Statement] = Field(default_factory=list, max_length=40)
    qualifications: list[Statement] = Field(default_factory=list, max_length=40)
    required_skills: list[SkillName] = Field(default_factory=list, max_length=40)
    preferred_skills: list[SkillName] = Field(default_factory=list, max_length=40)
    status: JobStatus = JobStatus.OPEN
    weights: Weights | None = None

    @model_validator(mode="after")
    def _years(self):
        if self.max_years is not None and self.max_years < self.min_years:
            raise ValueError("Maximum years must not be below minimum years.")
        return self


class JobStats(BaseModel):
    candidates: int = 0
    screened: int = 0
    shortlisted: int = 0
    average_score: float | None = None
    top_score: float | None = None


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    department: str | None
    location: str | None
    employment_type: str | None
    experience_level: str | None
    min_years: float
    max_years: float | None
    education_level: str
    education_fields: list[str]
    description: str
    responsibilities: list[str]
    qualifications: list[str]
    required_skills: list[str]
    preferred_skills: list[str]
    status: str
    weights: dict | None
    created_at: datetime
    updated_at: datetime
    stats: JobStats

    @classmethod
    def of(cls, job, stats: JobStats | None = None) -> "JobOut":
        plain = {f: getattr(job, f) for f in cls.model_fields
                 if f not in ("required_skills", "preferred_skills", "stats")}
        return cls(**plain, stats=stats or JobStats(),
                   required_skills=sorted(job.skill_names(SkillImportance.REQUIRED)),
                   preferred_skills=sorted(job.skill_names(SkillImportance.PREFERRED)))


class JobStatusIn(BaseModel):
    status: JobStatus


class WeightsIn(BaseModel):
    """Null returns the job to the recruiter's default weights."""

    weights: Weights | None


class AdvertIn(BaseModel):
    text: str = Field(min_length=40, max_length=20000)


class LanguageCheckIn(BaseModel):
    text: str = Field(max_length=30000)
