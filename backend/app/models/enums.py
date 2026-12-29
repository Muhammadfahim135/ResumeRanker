from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "admin"
    RECRUITER = "recruiter"
    CANDIDATE = "candidate"


class TokenPurpose(StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"  # noqa: S105


class JobStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    PAUSED = "paused"
    CLOSED = "closed"


class SkillImportance(StrEnum):
    REQUIRED = "required"
    PREFERRED = "preferred"


class ApplicationStatus(StrEnum):
    """Pipeline stages, in order. Only people move candidates between them."""

    NEW = "new_application"
    RESUME_UPLOADED = "resume_uploaded"
    UNDER_REVIEW = "under_review"
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview_scheduled"
    SELECTED = "selected"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"


class ResumeStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    PARSED = "parsed"
    FAILED = "failed"


class VersionKind(StrEnum):
    PARSED = "parsed"  # produced by the parser
    CORRECTED = "corrected"  # edited by a person
    IMPROVED = "improved"  # suggestions; never used for scoring


class HistoryEvent(StrEnum):
    SCREENED = "screened"
    STATUS_CHANGED = "status_changed"
    NOTE = "note"
    CORRECTED = "corrected"


class EducationLevel(StrEnum):
    NONE = "none"
    HIGH_SCHOOL = "high_school"
    DIPLOMA = "diploma"
    BACHELOR = "bachelor"
    MASTER = "master"
    DOCTORATE = "doctorate"


EDUCATION_RANK = {level.value: rank for rank, level in enumerate(EducationLevel)}


def values(enum: type[StrEnum]) -> str:
    """SQL list for a CHECK constraint."""
    return ", ".join(f"'{member.value}'" for member in enum)
