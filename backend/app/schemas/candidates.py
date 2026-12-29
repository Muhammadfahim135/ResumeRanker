import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.models.enums import ApplicationStatus
from app.schemas.common import Line, OptionalLine

Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ApplicationOut(BaseModel):
    job_id: uuid.UUID
    job_title: str
    status: str
    status_changed_at: datetime
    score: float | None = None

    @classmethod
    def of(cls, application, score=None) -> "ApplicationOut":
        return cls(job_id=application.job_id, job_title=application.job.title, status=application.status,
                   status_changed_at=application.status_changed_at, score=score)


class CandidateRow(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    location: str | None
    headline: str | None
    experience_years: float | None
    education_level: str
    top_skills: list[str]
    applications: list[ApplicationOut]
    best_score: float | None
    has_resume: bool
    created_at: datetime


class ResumeOut(BaseModel):
    id: uuid.UUID
    candidate_id: uuid.UUID | None
    candidate_name: str | None
    batch_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    status: str
    error: str | None
    warnings: list[str]
    page_count: int | None
    ocr_used: bool
    processing_ms: int | None
    target_job_id: uuid.UUID | None
    similar_candidate_id: uuid.UUID | None = None
    missing: list[str] = []
    confidence: float | None = None
    created_at: datetime


class CandidateIn(BaseModel):
    full_name: Line
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=60)
    location: OptionalLine = None
    headline: OptionalLine = None
    summary: str | None = Field(None, max_length=4000)
    job_id: uuid.UUID | None = None


class CandidateUpdate(BaseModel):
    full_name: Line | None = None
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=60)
    location: OptionalLine = None
    headline: OptionalLine = None
    summary: str | None = Field(None, max_length=4000)


class CandidateDetail(BaseModel):
    id: uuid.UUID
    name: str
    full_name: str | None
    email: str | None
    phone: str | None
    location: str | None
    headline: str | None
    summary: str | None
    links: list[str]
    experience_years: float | None
    education_level: str
    created_at: datetime
    applications: list[ApplicationOut]
    resumes: list[ResumeOut]
    data: dict | None
    version_kind: str | None
    version_no: int | None


class HistoryOut(BaseModel):
    id: uuid.UUID
    event: str
    job_id: uuid.UUID | None
    job_title: str | None
    from_status: str | None
    to_status: str | None
    overall_score: float | None
    note: str | None
    created_at: datetime


class StatusIn(BaseModel):
    status: ApplicationStatus
    note: Note | None = None


class NoteIn(BaseModel):
    note: Note
    job_id: uuid.UUID | None = None


class PairIn(BaseModel):
    candidate_id: uuid.UUID
    job_id: uuid.UUID
