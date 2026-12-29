import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin
from app.models.enums import EducationLevel, JobStatus, SkillImportance, values

EMBEDDING_DIM = 384


class Skill(Base):
    """Skill catalogue, shared by jobs and resumes. Names are canonical."""

    __tablename__ = "skills"
    __table_args__ = (
        Index("uq_skills_name_lower", func.lower(text("name")), unique=True),
        CheckConstraint("kind in ('technical', 'soft')", name="kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="technical")


class Job(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(f"status in ({values(JobStatus)})", name="status"),
        CheckConstraint(f"education_level in ({values(EducationLevel)})", name="education_level"),
        CheckConstraint("min_years >= 0", name="min_years"),
        CheckConstraint("max_years is null or max_years >= min_years", name="years_range"),
        Index("ix_jobs_owner_id_status", "owner_id", "status"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(160))
    department: Mapped[str | None] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(160))
    employment_type: Mapped[str | None] = mapped_column(String(40))
    experience_level: Mapped[str | None] = mapped_column(String(40))
    min_years: Mapped[float] = mapped_column(Numeric(4, 1), default=0)
    max_years: Mapped[float | None] = mapped_column(Numeric(4, 1))
    education_level: Mapped[str] = mapped_column(String(20), default=EducationLevel.NONE)
    education_fields: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    description: Mapped[str] = mapped_column(Text)
    responsibilities: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    qualifications: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.OPEN)
    # Matching weights for this job; null means "use my defaults".
    weights: Mapped[dict | None] = mapped_column(JSONB)
    # Last change that affects scores, used to mark older results as out of date.
    criteria_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    skills: Mapped[list["JobSkill"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", lazy="selectin"
    )
    requirements: Mapped[list["JobRequirement"]] = relationship(
        cascade="all, delete-orphan", order_by="JobRequirement.position"
    )

    def skill_names(self, importance: SkillImportance) -> list[str]:
        return [js.skill.name for js in self.skills if js.importance == importance]


class JobSkill(Base):
    __tablename__ = "job_skills"
    __table_args__ = (CheckConstraint(f"importance in ({values(SkillImportance)})", name="importance"),)

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), primary_key=True, index=True)
    importance: Mapped[str] = mapped_column(String(16))

    job: Mapped[Job] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(lazy="joined")


class JobRequirement(Base):
    """One requirement statement of a job with its embedding, for semantic matching."""

    __tablename__ = "job_requirements"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
