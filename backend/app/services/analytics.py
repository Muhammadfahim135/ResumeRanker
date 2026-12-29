"""Dashboard and analytics figures. Everything is computed from the database when asked for."""

from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import (
    ActivityLog,
    Application,
    AssistantConversation,
    Candidate,
    ExtractedSkill,
    Job,
    JobSkill,
    Resume,
    Role,
    ScreeningHistory,
    ScreeningResult,
    ScreeningRun,
    Skill,
    User,
)
from app.models.enums import (
    ApplicationStatus,
    EducationLevel,
    HistoryEvent,
    JobStatus,
    ResumeStatus,
)

STAGES = [s.value for s in ApplicationStatus]
ADVANCED = [ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW, ApplicationStatus.SELECTED]
SCORE_BANDS = [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]
EXPERIENCE_BANDS = [("Under 1 year", 0, 12), ("1 to 3 years", 12, 36), ("3 to 5 years", 36, 60),
                    ("5 to 8 years", 60, 96), ("8 years or more", 96, 10_000)]


def _count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _number(value) -> float | None:
    return None if value is None else round(float(value), 1)


def _bands(score) -> list:
    return [func.sum(case(((score >= low) & (score < high), 1), else_=0)) for low, high in SCORE_BANDS]


def _band_counts(counts) -> list[dict]:
    return [{"band": f"{low} to {min(high, 100)}", "count": int(n or 0)} for (low, high), n in zip(SCORE_BANDS, counts, strict=True)]


def _active_resume_ids(owner_id):
    """Latest readable resume per candidate, so people with several resumes count once."""
    return (select(Resume.id).where(Resume.owner_id == owner_id, Resume.status == ResumeStatus.PARSED)
            .distinct(Resume.candidate_id).order_by(Resume.candidate_id, Resume.created_at.desc()))


def dashboard(db: Session, user: User) -> dict:
    own_jobs = select(Job.id).where(Job.owner_id == user.id)
    stages = dict(db.execute(select(Application.status, func.count()).where(Application.job_id.in_(own_jobs))
                             .group_by(Application.status)).all())
    applied = select(ScreeningResult).join(Application, (Application.job_id == ScreeningResult.job_id)
                                           & (Application.candidate_id == ScreeningResult.candidate_id)).where(
        ScreeningResult.job_id.in_(own_jobs)).subquery()
    average, *bands = db.execute(select(func.avg(applied.c.overall_score), *_bands(applied.c.overall_score))).one()
    today = datetime.now(UTC).date()
    week_ago = datetime.now(UTC) - timedelta(days=7)
    top = db.execute(
        select(ScreeningResult, Job.title, Application.status)
        .join(Job, Job.id == ScreeningResult.job_id)
        .join(Application, (Application.job_id == ScreeningResult.job_id)
              & (Application.candidate_id == ScreeningResult.candidate_id))
        .where(Job.owner_id == user.id, Job.status == JobStatus.OPEN, Application.status != ApplicationStatus.REJECTED)
        .order_by(ScreeningResult.overall_score.desc()).limit(6)).unique()
    jobs = db.execute(
        select(Job, func.count(Application.id),
               func.sum(case((Application.status.in_(ADVANCED), 1), else_=0)))
        .outerjoin(Application, Application.job_id == Job.id).where(Job.owner_id == user.id, Job.status == JobStatus.OPEN)
        .group_by(Job.id).order_by(func.count(Application.id).desc(), Job.created_at.desc()).limit(5)).unique()
    activity = db.scalars(select(ActivityLog).where(ActivityLog.actor_id == user.id, ActivityLog.entity_type.is_not(None))
                          .order_by(ActivityLog.created_at.desc()).limit(8))
    own_people = (Candidate.owner_id == user.id, Candidate.is_self.is_(False))
    waiting = db.scalar(select(func.count(func.distinct(applied.c.candidate_id))).where(applied.c.needs_review))
    return {
        "totals": {
            "candidates": _count(db, Candidate, *own_people),
            "candidates_this_week": _count(db, Candidate, *own_people, Candidate.created_at >= week_ago),
            "active_jobs": _count(db, Job, Job.owner_id == user.id, Job.status == JobStatus.OPEN),
            "jobs": _count(db, Job, Job.owner_id == user.id),
            "resumes_processed": _count(db, Resume, Resume.owner_id == user.id, Resume.status == ResumeStatus.PARSED),
            "resumes_failed": _count(db, Resume, Resume.owner_id == user.id, Resume.status == ResumeStatus.FAILED),
            "resumes_waiting": _count(db, Resume, Resume.owner_id == user.id,
                                      Resume.status.in_([ResumeStatus.QUEUED, ResumeStatus.PROCESSING])),
            "shortlisted": stages.get(ApplicationStatus.SHORTLISTED, 0),
            "interviews": stages.get(ApplicationStatus.INTERVIEW, 0),
            "selected": stages.get(ApplicationStatus.SELECTED, 0),
            "average_score": _number(average), "needs_review": waiting or 0,
        },
        "pipeline": [{"status": s, "count": stages.get(s, 0)} for s in STAGES],
        "top_candidates": [
            {"candidate_id": r.candidate_id, "job_id": r.job_id, "name": r.candidate.display_name,
             "headline": r.candidate.headline, "job_title": title, "score": float(r.overall_score), "status": status,
             "needs_review": r.needs_review} for r, title, status in top],
        "active_jobs": [{"id": j.id, "title": j.title, "department": j.department, "candidates": n,
                         "advanced": int(a or 0), "created_at": j.created_at} for j, n, a in jobs],
        "applications": _series(db, user, today - timedelta(days=29), today, None),
        "scores": _band_counts(bands),
        "activity": [{"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
                      "entity_label": a.entity_label, "details": a.details, "created_at": a.created_at}
                     for a in activity],
    }


def _series(db: Session, user: User, start: date, end: date, job_id) -> list[dict]:
    """New applications per day, or per week for long periods. Empty periods are included."""
    weekly = (end - start).days > 92
    day = func.date(Application.created_at)
    query = (select(day, func.count()).join(Job, Job.id == Application.job_id)
             .where(Job.owner_id == user.id, *_between(Application.created_at, start, end)).group_by(day))
    if job_id:
        query = query.where(Application.job_id == job_id)
    counts = dict(db.execute(query).all())
    if not weekly:
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        return [{"date": d, "count": counts.get(d, 0)} for d in days]
    weeks: dict[date, int] = {}
    cursor = start - timedelta(days=start.weekday())
    while cursor <= end:
        weeks[cursor] = 0
        cursor += timedelta(days=7)
    for d, n in counts.items():
        weeks[d - timedelta(days=d.weekday())] += n
    return [{"date": d, "count": n} for d, n in weeks.items()]


def _between(column, start: date, end: date) -> tuple:
    return (column >= datetime.combine(start, time.min, UTC),
            column < datetime.combine(end + timedelta(days=1), time.min, UTC))


def overview(db: Session, user: User, start: date, end: date, job_id=None) -> dict:
    """Recruitment analytics for a period, optionally for one job."""
    people = [Candidate.owner_id == user.id, Candidate.is_self.is_(False), *_between(Candidate.created_at, start, end)]
    applied = [Job.owner_id == user.id, *_between(Application.created_at, start, end)]
    if job_id:
        people.append(Candidate.id.in_(select(Application.candidate_id).where(Application.job_id == job_id)))
        applied.append(Application.job_id == job_id)
    candidate_ids = select(Candidate.id).where(*people)
    resumes = select(Resume.id).where(Resume.id.in_(_active_resume_ids(user.id)), Resume.candidate_id.in_(candidate_ids))

    skills = db.execute(
        select(Skill.name, Skill.category, func.count()).join(ExtractedSkill, ExtractedSkill.skill_id == Skill.id)
        .where(ExtractedSkill.resume_id.in_(resumes), Skill.kind == "technical")
        .group_by(Skill.name, Skill.category).order_by(func.count().desc(), Skill.name).limit(12)).all()

    # Supply (candidates with the skill) next to demand (open jobs that ask for it).
    jobs = [Job.owner_id == user.id, Job.id == job_id if job_id else Job.status == JobStatus.OPEN]
    demand = db.execute(
        select(Skill.id, Skill.name, func.count()).join(JobSkill, JobSkill.skill_id == Skill.id)
        .join(Job, Job.id == JobSkill.job_id).where(*jobs, JobSkill.importance == "required")
        .group_by(Skill.id, Skill.name).order_by(func.count().desc(), Skill.name).limit(12)).all()
    supply = dict(db.execute(
        select(ExtractedSkill.skill_id, func.count()).where(
            ExtractedSkill.resume_id.in_(resumes), ExtractedSkill.skill_id.in_([d[0] for d in demand]))
        .group_by(ExtractedSkill.skill_id)).all())

    results = (select(ScreeningResult).join(Job, Job.id == ScreeningResult.job_id)
               .join(Application, (Application.job_id == ScreeningResult.job_id)
                     & (Application.candidate_id == ScreeningResult.candidate_id)).where(*applied))
    score = results.with_only_columns(
        *_bands(ScreeningResult.overall_score), func.count(), func.avg(ScreeningResult.overall_score),
        func.percentile_cont(0.5).within_group(ScreeningResult.overall_score),
        *(func.avg(getattr(ScreeningResult, f"{k}_score")) for k in _SIGNALS),
        func.sum(case((ScreeningResult.needs_review, 1), else_=0)))
    row = db.execute(score).one()
    bands, (screened, mean, median), signals, review = row[:5], row[5:8], row[8:13], row[13]

    stages = dict(db.execute(select(Application.status, func.count()).join(Job, Job.id == Application.job_id)
                             .where(*applied).group_by(Application.status)).all())
    by_job = db.execute(
        select(Job.id, Job.title, func.count(Application.id), func.avg(ScreeningResult.overall_score),
               func.sum(case((Application.status.in_(ADVANCED), 1), else_=0)),
               func.sum(case((Application.status == ApplicationStatus.SELECTED, 1), else_=0)))
        .join(Application, Application.job_id == Job.id)
        .outerjoin(ScreeningResult, (ScreeningResult.job_id == Application.job_id)
                   & (ScreeningResult.candidate_id == Application.candidate_id))
        .where(*applied).group_by(Job.id, Job.title).order_by(func.count(Application.id).desc()).limit(10)).all()

    months = [m for m, in db.execute(select(Candidate.total_experience_months).where(*people))]
    known = [m for m in months if m is not None]
    education = dict(db.execute(select(Candidate.education_level, func.count()).where(*people)
                                .group_by(Candidate.education_level)).all())
    total = sum(stages.values())
    advanced = sum(stages.get(s, 0) for s in ADVANCED)
    decided = _first_decision_days(db, applied)
    processing = db.execute(select(
        func.count(), func.sum(case((Resume.status == ResumeStatus.PARSED, 1), else_=0)),
        func.sum(case((Resume.status == ResumeStatus.FAILED, 1), else_=0)),
        func.avg(Resume.processing_ms), func.sum(case((Resume.ocr_used, 1), else_=0)))
        .where(Resume.owner_id == user.id, *_between(Resume.created_at, start, end),
               *([Resume.target_job_id == job_id] if job_id else []))).one()
    return {
        "period": {"start": start, "end": end},
        "totals": {"applications": total, "candidates": len(months), "screened": screened,
                   "average_score": _number(mean), "median_score": _number(median), "needs_review": int(review or 0)},
        "skills": [{"skill": n, "category": c, "candidates": k} for n, c, k in skills],
        "skill_demand": [{"skill": name, "jobs": n, "candidates": supply.get(skill_id, 0)}
                         for skill_id, name, n in demand],
        "scores": _band_counts(bands),
        "signals": [{"key": k, "average": _number(v)} for k, v in zip(_SIGNALS, signals, strict=True)],
        "applications": _series(db, user, start, end, job_id),
        "pipeline": [{"status": s, "count": stages.get(s, 0)} for s in STAGES],
        "experience": [*({"band": label, "count": sum(low <= m < high for m in known)}
                         for label, low, high in EXPERIENCE_BANDS),
                       *([{"band": "Unknown", "count": len(months) - len(known)}] if len(known) < len(months) else [])],
        "education": [{"level": level.value, "count": education.get(level.value, 0)} for level in EducationLevel],
        "jobs": [{"id": i, "title": t, "applications": n, "average_score": _number(s), "advanced": int(a or 0),
                  "selected": int(c or 0)} for i, t, n, s, a, c in by_job],
        "performance": {
            "advance_rate": round(100 * advanced / total, 1) if total else None,
            "average_days_to_decision": decided,
            "resumes": processing[0], "parsed": int(processing[1] or 0), "failed": int(processing[2] or 0),
            "average_processing_ms": None if processing[3] is None else round(float(processing[3])),
            "ocr_resumes": int(processing[4] or 0),
        },
    }


_SIGNALS = ("keyword", "semantic", "skills", "experience", "education")


def _first_decision_days(db: Session, applied: list) -> float | None:
    """Average days from application to the first shortlist, interview, selection or rejection."""
    first = (select(ScreeningHistory.job_id, ScreeningHistory.candidate_id,
                    func.min(ScreeningHistory.created_at).label("decided_at"))
             .where(ScreeningHistory.event == HistoryEvent.STATUS_CHANGED,
                    ScreeningHistory.to_status.in_([*ADVANCED, ApplicationStatus.REJECTED]))
             .group_by(ScreeningHistory.job_id, ScreeningHistory.candidate_id).subquery())
    seconds = db.scalar(
        select(func.avg(func.extract("epoch", first.c.decided_at - Application.created_at)))
        .join(Job, Job.id == Application.job_id)
        .join(first, (first.c.job_id == Application.job_id) & (first.c.candidate_id == Application.candidate_id))
        .where(*applied))
    return None if seconds is None else round(float(seconds) / 86400, 1)


def system_overview(db: Session) -> dict:
    """Platform figures for administrators. Aggregates only, never candidate details."""
    now = datetime.now(UTC)
    month = now - timedelta(days=30)
    roles = dict(db.execute(select(Role.name, func.count(User.id)).outerjoin(User, User.role_id == Role.id)
                            .group_by(Role.name)).all())
    resumes = dict(db.execute(select(Resume.status, func.count()).group_by(Resume.status)).all())
    day = func.date(User.created_at)
    signups = dict(db.execute(select(day, func.count()).where(User.created_at >= month).group_by(day)).all())
    uploads_day = func.date(Resume.created_at)
    uploads = dict(db.execute(select(uploads_day, func.count()).where(Resume.created_at >= month)
                              .group_by(uploads_day)).all())
    days = [(now - timedelta(days=i)).date() for i in range(29, -1, -1)]
    recruiters = db.execute(
        select(User.id, User.full_name, User.last_login_at,
               select(func.count()).select_from(Job).where(Job.owner_id == User.id).scalar_subquery(),
               select(func.count()).select_from(Candidate).where(
                   Candidate.owner_id == User.id, Candidate.is_self.is_(False)).scalar_subquery(),
               select(func.count()).select_from(ScreeningRun).where(ScreeningRun.owner_id == User.id).scalar_subquery())
        .join(Role, Role.id == User.role_id).where(Role.name == "recruiter")
        .order_by(User.last_login_at.desc().nulls_last()).limit(10)).all()
    return {
        "users": {"total": sum(roles.values()), "by_role": roles,
                  "active_30_days": _count(db, User, User.last_login_at >= month),
                  "deactivated": _count(db, User, User.is_active.is_(False)),
                  "unverified": _count(db, User, User.email_verified_at.is_(None))},
        "jobs": {"total": _count(db, Job), "open": _count(db, Job, Job.status == JobStatus.OPEN)},
        "candidates": _count(db, Candidate, Candidate.is_self.is_(False)),
        "resumes": {"total": sum(resumes.values()), "by_status": resumes,
                    "storage_bytes": int(db.scalar(select(func.coalesce(func.sum(Resume.size_bytes), 0)))),
                    "average_processing_ms": _number(db.scalar(select(func.avg(Resume.processing_ms))))},
        "screening": {"runs": _count(db, ScreeningRun), "runs_30_days": _count(db, ScreeningRun, ScreeningRun.created_at >= month),
                      "results": _count(db, ScreeningResult),
                      "average_ms": _number(db.scalar(select(func.avg(ScreeningRun.duration_ms))))},
        "assistant_conversations": _count(db, AssistantConversation),
        "activity": [{"date": d, "signups": signups.get(d, 0), "uploads": uploads.get(d, 0)} for d in days],
        "recruiters": [{"id": i, "name": n, "last_login_at": last, "jobs": j, "candidates": c, "screenings": s}
                       for i, n, last, j, c, s in recruiters],
    }
