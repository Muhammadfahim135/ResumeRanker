import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedMixin, TimestampMixin, UUIDMixin
from app.models.enums import (
    ApplicationStatus,
    EducationLevel,
    ResumeStatus,
    VersionKind,
    values,
)
from app.models.job import EMBEDDING_DIM, Job, Skill


class Candidate(UUIDMixin, TimestampMixin, Base):
    """A person's record, controlled by `owner_id`.

    For recruiters the owner is the recruiter who uploaded the resume. For candidate accounts
    the owner is the candidate and `is_self` is true. Every query is scoped by owner.
    """

    __tablename__ = "candidates"
    __table_args__ = (
        CheckConstraint(f"education_level in ({values(EducationLevel)})", name="education_level"),
        Index("ix_candidates_owner_id_email", "owner_id", "email"),
        Index("ix_candidates_owner_id_created_at", "owner_id", "created_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    is_self: Mapped[bool] = mapped_column(default=False)
    full_name: Mapped[str | None] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(60))
    location: Mapped[str | None] = mapped_column(String(160))
    headline: Mapped[str | None] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    links: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    total_experience_months: Mapped[int | None]
    education_level: Mapped[str] = mapped_column(String(20), default=EducationLevel.NONE)

    resumes: Mapped[list["Resume"]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="Resume.created_at.desc()",
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def display_name(self) -> str:
        return self.full_name or self.email or "Unnamed candidate"


class Application(UUIDMixin, TimestampMixin, Base):
    """A candidate considered for one job, with its pipeline stage."""

    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("job_id", "candidate_id"),
        CheckConstraint(f"status in ({values(ApplicationStatus)})", name="status"),
        Index("ix_applications_job_id_status", "job_id", "status"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(32), default=ApplicationStatus.NEW)
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    job: Mapped[Job] = relationship(lazy="joined")
    candidate: Mapped[Candidate] = relationship(back_populates="applications")


class Resume(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "resumes"
    __table_args__ = (
        CheckConstraint(f"status in ({values(ResumeStatus)})", name="status"),
        Index("ix_resumes_owner_id_sha256", "owner_id", "sha256"),
        Index("ix_resumes_owner_id_text_hash", "owner_id", "text_hash"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Null until parsing identifies (or creates) the candidate.
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    # The job chosen at upload, if any.
    target_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    text_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default=ResumeStatus.QUEUED, index=True)
    error: Mapped[str | None] = mapped_column(String(500))
    warnings: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    page_count: Mapped[int | None]
    ocr_used: Mapped[bool] = mapped_column(default=False)
    raw_text: Mapped[str | None] = mapped_column(Text)
    processing_ms: Mapped[int | None]
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Another resume of the same owner with near-identical content.
    similar_to_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL"), index=True
    )

    candidate: Mapped[Candidate | None] = relationship(back_populates="resumes")
    versions: Mapped[list["ResumeVersion"]] = relationship(
        back_populates="resume",
        cascade="all, delete-orphan",
        order_by="ResumeVersion.version_no",
    )
    skills: Mapped[list["ExtractedSkill"]] = relationship(cascade="all, delete-orphan")
    chunks: Mapped[list["ResumeChunk"]] = relationship(cascade="all, delete-orphan")

    @property
    def current_version(self) -> "ResumeVersion | None":
        """Latest factual version. Improvement drafts are never treated as facts."""
        factual = [v for v in self.versions if v.kind != VersionKind.IMPROVED]
        return factual[-1] if factual else None


class ResumeVersion(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "resume_versions"
    __table_args__ = (
        UniqueConstraint("resume_id", "version_no"),
        CheckConstraint(f"kind in ({values(VersionKind)})", name="kind"),
    )

    resume_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"))
    version_no: Mapped[int]
    kind: Mapped[str] = mapped_column(String(16))
    data: Mapped[dict] = mapped_column(JSONB)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    resume: Mapped[Resume] = relationship(back_populates="versions")


class ExtractedSkill(Base):
    __tablename__ = "extracted_skills"
    __table_args__ = (UniqueConstraint("resume_id", "skill_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"))
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), index=True)
    confidence: Mapped[float] = mapped_column(Numeric(3, 2))
    sections: Mapped[list] = mapped_column(JSONB, default=list)
    evidence: Mapped[str | None] = mapped_column(String(300))

    skill: Mapped[Skill] = relationship(lazy="joined")


class ResumeChunk(Base):
    """A passage of a resume with its embedding, for semantic matching and search."""

    __tablename__ = "resume_chunks"
    __table_args__ = (
        Index(
            "ix_resume_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(32))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))


class ResumeAnalysis(UUIDMixin, CreatedMixin, Base):
    """A stored quality analysis or improvement report."""

    __tablename__ = "resume_analyses"
    __table_args__ = (CheckConstraint("kind in ('analysis', 'improvement')", name="kind"),)

    resume_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    engine: Mapped[str] = mapped_column(String(80))
    result: Mapped[dict] = mapped_column(JSONB)
