import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedMixin, TimestampMixin, UUIDMixin
from app.models.candidate import Candidate
from app.models.enums import HistoryEvent, values
from app.models.job import Job

Score = Numeric(5, 2)


class ScreeningRun(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "screening_runs"
    __table_args__ = (
        CheckConstraint("status in ('running', 'completed', 'failed')", name="status"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trigger: Mapped[str] = mapped_column(String(16), default="manual")
    status: Mapped[str] = mapped_column(String(16), default="running")
    candidate_count: Mapped[int] = mapped_column(default=0)
    average_score: Mapped[float | None] = mapped_column(Score)
    weights: Mapped[dict] = mapped_column(JSONB)
    duration_ms: Mapped[int | None]
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[Job] = relationship(lazy="joined")


class ScreeningResult(UUIDMixin, TimestampMixin, Base):
    """The current match between a candidate and a job. Past ones live in the history."""

    __tablename__ = "screening_results"
    __table_args__ = (
        UniqueConstraint("job_id", "candidate_id"),
        CheckConstraint("overall_score between 0 and 100", name="overall_range"),
        Index("ix_screening_results_job_id_overall_score", "job_id", "overall_score"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("screening_runs.id", ondelete="SET NULL"), index=True
    )
    overall_score: Mapped[float] = mapped_column(Score)
    # Null means the signal could not be assessed; its weight was redistributed.
    keyword_score: Mapped[float | None] = mapped_column(Score)
    semantic_score: Mapped[float | None] = mapped_column(Score)
    skills_score: Mapped[float | None] = mapped_column(Score)
    experience_score: Mapped[float | None] = mapped_column(Score)
    education_score: Mapped[float | None] = mapped_column(Score)
    weights: Mapped[dict] = mapped_column(JSONB)
    details: Mapped[dict] = mapped_column(JSONB)
    needs_review: Mapped[bool] = mapped_column(default=False)
    engine_version: Mapped[str] = mapped_column(String(32))
    # Digest of the job, resume and weights that produced this score.
    input_hash: Mapped[str] = mapped_column(String(64))

    candidate: Mapped[Candidate] = relationship(lazy="joined")
    job: Mapped[Job] = relationship(lazy="select")


class ScreeningHistory(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "screening_history"
    __table_args__ = (
        CheckConstraint(f"event in ({values(HistoryEvent)})", name="event"),
        Index("ix_screening_history_candidate_id_created_at", "candidate_id", "created_at"),
    )

    candidate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event: Mapped[str] = mapped_column(String(20))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    overall_score: Mapped[float | None] = mapped_column(Score)
    note: Mapped[str | None] = mapped_column(Text)

    job: Mapped[Job | None] = relationship(lazy="joined")


comparison_members = Table(
    "comparison_members",
    Base.metadata,
    Column(
        "comparison_id",
        ForeignKey("candidate_comparisons.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("candidate_id", ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True, index=True),
    Column("position", Integer, nullable=False, server_default="0"),
)


class CandidateComparison(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "candidate_comparisons"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))

    members: Mapped[list[Candidate]] = relationship(secondary=comparison_members)
    job: Mapped[Job | None] = relationship(lazy="joined")


class InterviewQuestion(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        CheckConstraint(
            "category in ('technical', 'hr', 'behavioral', 'scenario', 'project')",
            name="category",
        ),
        Index("ix_interview_questions_candidate_id_job_id", "candidate_id", "job_id"),
    )

    candidate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(16))
    difficulty: Mapped[str] = mapped_column(String(16))
    question: Mapped[str] = mapped_column(Text)
    # Why this question is asked: the resume or job fact it is based on.
    based_on: Mapped[str] = mapped_column(Text)
    evaluation_criteria: Mapped[list] = mapped_column(JSONB, default=list)
    answer_guidance: Mapped[str] = mapped_column(Text)
    engine: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(default=0)
