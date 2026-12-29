"""Notifications, preferences and the signed-in person's own activity."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update

from app.api.deps import DB, CandidateUser, CurrentUser, RecruiterUser
from app.core.errors import NotFound
from app.models import ActivityLog, Candidate, Notification, Resume, ResumeAnalysis
from app.models.enums import ResumeStatus
from app.schemas.account import Preferences
from app.schemas.candidates import CandidateUpdate
from app.schemas.common import ActivityOut, Message, Page
from app.services import platform, profiles

router = APIRouter(tags=["Workspace"])
portal = APIRouter(prefix="/me", tags=["Candidate Portal"])


@router.get("/notifications")
def notifications(user: CurrentUser, db: DB, limit: int = Query(20, ge=1, le=100)):
    """Your latest notifications."""
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc()).limit(limit))
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [
        {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
         "read": n.read_at is not None, "created_at": n.created_at} for n in rows]}


@router.post("/notifications/read", response_model=Message)
def mark_read(user: CurrentUser, db: DB, notification_id: uuid.UUID | None = None):
    """Mark one notification, or all of them, as read."""
    query = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if notification_id:
        query = query.where(Notification.id == notification_id)
    db.execute(query.values(read_at=datetime.now(UTC)))
    db.commit()
    return Message(message="Marked as read.")


@router.get("/activity", response_model=Page[ActivityOut])
def my_activity(user: CurrentUser, db: DB, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """What you did, newest first."""
    query = select(ActivityLog).where(ActivityLog.actor_id == user.id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(ActivityLog.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return Page(total=total, page=page, page_size=page_size, items=[
        ActivityOut(id=a.id, action=a.action, actor=user.full_name, entity_type=a.entity_type,
                    entity_id=a.entity_id, entity_label=a.entity_label, details=a.details, created_at=a.created_at)
        for a in rows])


@router.get("/preferences", response_model=Preferences)
def get_preferences(user: RecruiterUser, db: DB):
    """Automatic scoring, notifications and default weights."""
    saved = user.recruiter.preferences or {}
    return Preferences(weights=saved.get("weights") or platform.load(db).default_weights,
                       uses_platform_weights=not saved.get("weights"),
                       auto_screen=saved.get("auto_screen", True),
                       notify_on_processing=saved.get("notify_on_processing", True))


@router.put("/preferences", response_model=Preferences)
def save_preferences(body: Preferences, user: RecruiterUser, db: DB):
    """Default weights apply to jobs without their own. Results show as outdated until screened again."""
    user.recruiter.preferences = {
        "weights": None if body.uses_platform_weights else body.weights.model_dump(),
        "auto_screen": body.auto_screen, "notify_on_processing": body.notify_on_processing}
    db.commit()
    return get_preferences(user, db)


# --- Candidate portal --------------------------------------------------------------------------


def _self(db, user) -> Candidate:
    candidate = db.scalar(select(Candidate).where(Candidate.owner_id == user.id, Candidate.is_self))
    if candidate is None:
        raise NotFound("Your profile was not found.")
    return candidate


@portal.get("/profile")
def my_profile(user: CandidateUser, db: DB):
    """A candidate's own profile and what is known from their latest resume."""
    candidate = _self(db, user)
    resume = profiles.active_resume(db, candidate)
    data = resume.current_version.data if resume else None
    months = candidate.total_experience_months
    fields = ("full_name", "email", "phone", "location", "headline", "summary")
    filled = sum(bool(getattr(candidate, f)) for f in fields) + bool(resume)
    counts = dict(db.execute(select(Resume.status, func.count()).where(Resume.owner_id == user.id)
                             .group_by(Resume.status)).all())
    analyses = db.scalar(select(func.count()).select_from(ResumeAnalysis).join(
        Resume, Resume.id == ResumeAnalysis.resume_id).where(Resume.owner_id == user.id))
    return {
        **{f: getattr(candidate, f) for f in fields}, "links": candidate.links,
        "education_level": candidate.education_level,
        "experience_years": None if months is None else round(months / 12, 1),
        "completeness": round(100 * filled / (len(fields) + 1)),
        "missing_fields": [f for f in fields if not getattr(candidate, f)] + ([] if resume else ["resume"]),
        "resume_id": resume.id if resume else None, "data": data,
        "resumes": sum(counts.values()), "resumes_ready": counts.get(ResumeStatus.PARSED, 0), "analyses": analyses,
    }


@portal.patch("/profile")
def update_my_profile(body: CandidateUpdate, user: CandidateUser, db: DB):
    """Change your own details. They are kept when a new resume is uploaded."""
    candidate = _self(db, user)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(candidate, field, value or None)
    db.commit()
    return my_profile(user, db)
