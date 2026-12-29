import uuid
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, IP, RecruiterUser, owned
from app.api.v1.resumes import to_out as resume_out
from app.core.errors import NotFound
from app.models import (
    Application,
    Candidate,
    ExtractedSkill,
    Job,
    Resume,
    ScreeningHistory,
    ScreeningResult,
    Skill,
)
from app.models.enums import EDUCATION_RANK, ApplicationStatus, EducationLevel, HistoryEvent
from app.nlp.skills import normalise_skill
from app.schemas.candidates import (
    ApplicationOut,
    CandidateDetail,
    CandidateIn,
    CandidateRow,
    CandidateUpdate,
    HistoryOut,
    NoteIn,
    StatusIn,
)
from app.schemas.common import Message, Page
from app.services import accounts, audit, profiles, screening

router = APIRouter(prefix="/candidates", tags=["Candidate Management"])


def _years(candidate: Candidate) -> float | None:
    months = candidate.total_experience_months
    return None if months is None else round(months / 12, 1)


def _scores(db, candidate_ids) -> dict:
    rows = db.execute(select(ScreeningResult.candidate_id, ScreeningResult.job_id, ScreeningResult.overall_score)
                      .where(ScreeningResult.candidate_id.in_(candidate_ids)))
    return {(c, j): float(s) for c, j, s in rows}


@router.get("", response_model=Page[CandidateRow])
def list_candidates(
    user: RecruiterUser, db: DB, q: str = "", skills: list[str] = Query(default=[]),
    status: ApplicationStatus | None = None, job_id: uuid.UUID | None = None,
    min_years: float | None = Query(None, ge=0), education: EducationLevel | None = None,
    sort: Literal["newest", "name", "experience", "score"] = "newest",
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Search candidates by text, skills (all must match), stage, job, experience and education."""
    query = select(Candidate).where(Candidate.owner_id == user.id, Candidate.is_self.is_(False))
    if q:
        query = query.where(or_(*(column.icontains(q, autoescape=True) for column in
                                  (Candidate.full_name, Candidate.email, Candidate.headline, Candidate.location))))
    for raw in skills:
        query = query.where(exists().where(
            Resume.candidate_id == Candidate.id, ExtractedSkill.resume_id == Resume.id,
            ExtractedSkill.skill_id == Skill.id, func.lower(Skill.name) == normalise_skill(raw).lower()))
    if status or job_id:
        clause = exists().where(Application.candidate_id == Candidate.id)
        if status:
            clause = clause.where(Application.status == status)
        if job_id:
            clause = clause.where(Application.job_id == job_id)
        query = query.where(clause)
    if min_years is not None:
        query = query.where(Candidate.total_experience_months >= min_years * 12)
    if education:
        query = query.where(Candidate.education_level.in_(
            [level for level, rank in EDUCATION_RANK.items() if rank >= EDUCATION_RANK[education]]))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    best = (select(func.max(ScreeningResult.overall_score))
            .where(ScreeningResult.candidate_id == Candidate.id).scalar_subquery())
    order = {"newest": Candidate.created_at.desc(), "name": func.lower(Candidate.full_name).asc().nulls_last(),
             "experience": Candidate.total_experience_months.desc().nulls_last(),
             "score": best.desc().nulls_last()}[sort]
    rows = list(db.scalars(query.order_by(order, Candidate.id).offset((page - 1) * page_size).limit(page_size)))
    ids = [c.id for c in rows]
    scores = _scores(db, ids)
    resumes = profiles.active_resumes(db, ids)
    items = []
    for candidate in rows:
        resume = resumes.get(candidate.id)
        technical = sorted((s for s in resume.skills if s.skill.kind == "technical"),
                           key=lambda s: (-s.confidence, s.skill.name)) if resume else []
        mine = [score for (c, _), score in scores.items() if c == candidate.id]
        items.append(CandidateRow(
            id=candidate.id, name=candidate.display_name, email=candidate.email, phone=candidate.phone,
            location=candidate.location, headline=candidate.headline, experience_years=_years(candidate),
            education_level=candidate.education_level, top_skills=[s.skill.name for s in technical[:5]],
            applications=[ApplicationOut.of(a, scores.get((candidate.id, a.job_id))) for a in candidate.applications],
            best_score=max(mine, default=None), has_resume=resume is not None, created_at=candidate.created_at))
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=CandidateDetail, status_code=201)
def create_candidate(body: CandidateIn, user: RecruiterUser, db: DB, ip: IP):
    """Add a candidate by hand, before a resume is available."""
    job = owned(db, Job, body.job_id, user, "Job") if body.job_id else None
    candidate = Candidate(owner_id=user.id, **body.model_dump(exclude={"job_id"}))
    db.add(candidate)
    db.flush()
    if job:
        screening.ensure_application(db, candidate, job, user.id)
    audit.record(db, "candidate.created", actor_id=user.id, entity_type="candidate", entity_id=candidate.id,
                 label=candidate.display_name, ip=ip)
    db.commit()
    return _detail(db, candidate)


def _detail(db, candidate: Candidate) -> CandidateDetail:
    db.expire(candidate, ["applications", "resumes"])
    scores = _scores(db, [candidate.id])
    resumes = list(db.scalars(select(Resume).where(Resume.candidate_id == candidate.id)
                              .options(selectinload(Resume.versions)).order_by(Resume.created_at.desc())))
    active = profiles.active_resume(db, candidate)
    version = active.current_version if active else None
    plain = {f: getattr(candidate, f) for f in ("id", "full_name", "email", "phone", "location", "headline",
                                               "summary", "links", "education_level", "created_at")}
    return CandidateDetail(
        **plain, name=candidate.display_name, experience_years=_years(candidate),
        applications=[ApplicationOut.of(a, scores.get((candidate.id, a.job_id)))
                      for a in sorted(candidate.applications, key=lambda a: a.created_at)],
        resumes=[resume_out(r) for r in resumes], data=version.data if version else None,
        version_kind=version.kind if version else None, version_no=version.version_no if version else None)


@router.get("/{candidate_id}", response_model=CandidateDetail)
def get_candidate(candidate_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Profile, latest resume, and stage per job."""
    return _detail(db, owned(db, Candidate, candidate_id, user, "Candidate"))


@router.patch("/{candidate_id}", response_model=CandidateDetail)
def update_candidate(candidate_id: uuid.UUID, body: CandidateUpdate, user: RecruiterUser, db: DB, ip: IP):
    """Change contact details."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(candidate, field, value or None)
    audit.record(db, "candidate.updated", actor_id=user.id, entity_type="candidate", entity_id=candidate.id,
                 label=candidate.display_name, ip=ip)
    db.commit()
    return _detail(db, candidate)


@router.delete("/{candidate_id}", response_model=Message)
def delete_candidate(candidate_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP):
    """Permanently erase a candidate: profile, files, extracted data, scores and history."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    keys = accounts.delete_candidate(db, candidate)
    audit.record(db, "candidate.deleted", actor_id=user.id, entity_type="candidate", entity_id=candidate_id,
                 label="Deleted candidate", ip=ip)
    db.commit()
    accounts.remove_files(keys)
    return Message(message="The candidate and all related data have been deleted.")


# --- Pipeline ----------------------------------------------------------------------------------


@router.post("/{candidate_id}/applications/{job_id}", response_model=CandidateDetail, status_code=201)
def add_to_job(candidate_id: uuid.UUID, job_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP):
    """Consider a candidate for a job and score them against it."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    job = owned(db, Job, job_id, user, "Job")
    has_resume = profiles.active_resume(db, candidate) is not None
    stage = ApplicationStatus.RESUME_UPLOADED if has_resume else ApplicationStatus.NEW
    screening.ensure_application(db, candidate, job, user.id, stage)
    if has_resume:
        screening.screen(db, job, user, [candidate.id])
    audit.record(db, "application.created", actor_id=user.id, entity_type="candidate", entity_id=candidate.id,
                 label=candidate.display_name, ip=ip, job=job.title)
    db.commit()
    return _detail(db, candidate)


def _application(db, candidate_id, job_id) -> Application:
    application = db.scalar(select(Application).where(
        Application.candidate_id == candidate_id, Application.job_id == job_id))
    if application is None:
        raise NotFound("This candidate is not being considered for that job.")
    return application


@router.put("/{candidate_id}/applications/{job_id}", response_model=ApplicationOut)
def set_stage(candidate_id: uuid.UUID, job_id: uuid.UUID, body: StatusIn, user: RecruiterUser, db: DB, ip: IP):
    """Move a candidate to another pipeline stage. Only people do this; the system never does."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    application = _application(db, candidate_id, job_id)
    if application.status != body.status or body.note:
        previous = application.status
        screening.change_status(db, application, body.status, user.id, body.note)
        audit.record(db, "application.stage_changed", actor_id=user.id, entity_type="candidate",
                     entity_id=candidate.id, label=candidate.display_name, ip=ip, job=application.job.title,
                     previous=previous, status=body.status)
    db.commit()
    return ApplicationOut.of(application, _scores(db, [candidate_id]).get((candidate_id, job_id)))


@router.delete("/{candidate_id}/applications/{job_id}", response_model=Message)
def remove_from_job(candidate_id: uuid.UUID, job_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP):
    """Take a candidate out of a job's pipeline."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    application = _application(db, candidate_id, job_id)
    result = db.scalar(select(ScreeningResult).where(
        ScreeningResult.candidate_id == candidate_id, ScreeningResult.job_id == job_id))
    if result:
        db.delete(result)
    db.delete(application)
    audit.record(db, "application.removed", actor_id=user.id, entity_type="candidate", entity_id=candidate.id,
                 label=candidate.display_name, ip=ip, job=application.job.title)
    db.commit()
    return Message(message="The candidate was removed from this job.")


@router.get("/{candidate_id}/history", response_model=list[HistoryOut])
def history(candidate_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Scores, stage changes, corrections and notes, newest first."""
    owned(db, Candidate, candidate_id, user, "Candidate")
    rows = db.scalars(select(ScreeningHistory).where(ScreeningHistory.candidate_id == candidate_id)
                      # Being added and scored can share a timestamp; being added always comes first.
                      .order_by(ScreeningHistory.created_at.desc(), (ScreeningHistory.event == HistoryEvent.STATUS_CHANGED)
                                & ScreeningHistory.from_status.is_(None), ScreeningHistory.id).limit(200))
    return [HistoryOut(id=h.id, event=h.event, job_id=h.job_id, job_title=h.job.title if h.job else None,
                       from_status=h.from_status, to_status=h.to_status,
                       overall_score=None if h.overall_score is None else float(h.overall_score),
                       note=h.note, created_at=h.created_at) for h in rows]


@router.post("/{candidate_id}/notes", response_model=Message, status_code=201)
def add_note(candidate_id: uuid.UUID, body: NoteIn, user: RecruiterUser, db: DB):
    """Add a note. Notes never affect a score."""
    owned(db, Candidate, candidate_id, user, "Candidate")
    if body.job_id:
        owned(db, Job, body.job_id, user, "Job")
    db.add(ScreeningHistory(candidate_id=candidate_id, job_id=body.job_id, actor_id=user.id,
                            event=HistoryEvent.NOTE, note=body.note))
    db.commit()
    return Message(message="Note saved.")
