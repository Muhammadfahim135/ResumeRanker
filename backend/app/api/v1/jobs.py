import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.ai.job_writer import JobBrief, generate_job, inclusive_language
from app.api.deps import DB, IP, RecruiterUser, owned
from app.core.rate_limit import rate_limit
from app.models import Application, Job, ScreeningResult
from app.models.enums import JobStatus
from app.nlp.advert import read_advert
from app.schemas.common import Message, Page
from app.schemas.jobs import AdvertIn, JobIn, JobOut, JobStatusIn, LanguageCheckIn, WeightsIn
from app.services import audit, jobs, profiles

router = APIRouter(prefix="/jobs", tags=["Job Management"])


@router.get("", response_model=Page[JobOut])
def list_jobs(user: RecruiterUser, db: DB, q: str = "", status: JobStatus | None = None,
              department: str | None = None, page: int = Query(1, ge=1),
              page_size: int = Query(20, ge=1, le=100)):
    """Jobs, searched and filtered by status or department."""
    query = select(Job).where(Job.owner_id == user.id)
    if q:
        query = query.where(or_(Job.title.icontains(q, autoescape=True),
                                Job.department.icontains(q, autoescape=True)))
    if status:
        query = query.where(Job.status == status)
    if department:
        query = query.where(Job.department == department)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = list(db.scalars(query.order_by(Job.created_at.desc())
                           .offset((page - 1) * page_size).limit(page_size)))
    stats = jobs.stats(db, [j.id for j in rows])
    return Page(items=[JobOut.of(j, stats[j.id]) for j in rows], total=total, page=page, page_size=page_size)


@router.post("", response_model=JobOut, status_code=201)
def create_job(body: JobIn, user: RecruiterUser, db: DB, ip: IP):
    """Create a job."""
    job = Job(owner_id=user.id, title=body.title, description=body.description)
    db.add(job)
    db.flush()
    jobs.apply(db, job, body)
    profiles.sync_requirements(db, job)
    audit.record(db, "job.created", actor_id=user.id, entity_type="job", entity_id=job.id, label=job.title, ip=ip)
    db.commit()
    return JobOut.of(job)


@router.post("/generate", dependencies=[Depends(rate_limit("generate", 30, 60))])
def generate(body: JobBrief, _: RecruiterUser):
    """Draft a job description from a short brief. Nothing is saved."""
    return generate_job(body)


@router.post("/read-advert", dependencies=[Depends(rate_limit("generate", 30, 60))])
def read_job_advert(body: AdvertIn, _: RecruiterUser):
    """Suggest the fields of a job from a pasted advert. Nothing is saved."""
    return {**asdict(read_advert(body.text)), "language_notes": inclusive_language(body.text)}


@router.post("/language-check")
def language_check(body: LanguageCheckIn, _: RecruiterUser):
    """Find wording that can discourage applicants."""
    return {"notes": inclusive_language(body.text)}


@router.get("/departments", response_model=list[str])
def departments(user: RecruiterUser, db: DB):
    """Departments used in your jobs."""
    return list(db.scalars(select(Job.department).where(
        Job.owner_id == user.id, Job.department.is_not(None)).distinct().order_by(Job.department)))


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, user: RecruiterUser, db: DB):
    """One job with its criteria and totals."""
    job = owned(db, Job, job_id, user, "Job")
    return JobOut.of(job, jobs.stats(db, [job.id])[job.id])


@router.put("/{job_id}", response_model=JobOut)
def update_job(job_id: uuid.UUID, body: JobIn, user: RecruiterUser, db: DB, ip: IP):
    """Change a job. Its scores are marked as out of date."""
    job = owned(db, Job, job_id, user, "Job")
    changed = jobs.apply(db, job, body)
    audit.record(db, "job.updated", actor_id=user.id, entity_type="job", entity_id=job.id, label=job.title,
                 ip=ip, criteria_changed=changed)
    db.commit()
    return JobOut.of(job, jobs.stats(db, [job.id])[job.id])


@router.patch("/{job_id}/status", response_model=JobOut)
def set_status(job_id: uuid.UUID, body: JobStatusIn, user: RecruiterUser, db: DB, ip: IP):
    """Set a job to draft, open, paused or closed."""
    job = owned(db, Job, job_id, user, "Job")
    previous, job.status = job.status, body.status
    audit.record(db, "job.status_changed", actor_id=user.id, entity_type="job", entity_id=job.id,
                 label=job.title, ip=ip, previous=previous, status=body.status)
    db.commit()
    return JobOut.of(job, jobs.stats(db, [job.id])[job.id])


@router.put("/{job_id}/weights", response_model=JobOut)
def set_weights(job_id: uuid.UUID, body: WeightsIn, user: RecruiterUser, db: DB, ip: IP):
    """Set matching weights for this job. Run the screening again to apply them."""
    job = owned(db, Job, job_id, user, "Job")
    job.weights = body.weights.model_dump() if body.weights else None
    job.criteria_changed_at = datetime.now(UTC)
    audit.record(db, "job.weights_changed", actor_id=user.id, entity_type="job", entity_id=job.id,
                 label=job.title, ip=ip, weights=job.weights)
    db.commit()
    return JobOut.of(job, jobs.stats(db, [job.id])[job.id])


@router.delete("/{job_id}", response_model=Message)
def delete_job(job_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP):
    """Delete a job with its screening results. Candidates and resumes are kept."""
    job = owned(db, Job, job_id, user, "Job")
    audit.record(db, "job.deleted", actor_id=user.id, entity_type="job", entity_id=job.id, label=job.title, ip=ip)
    db.delete(job)
    db.commit()
    return Message(message="The job has been deleted.")


@router.get("/{job_id}/pipeline")
def pipeline(job_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Candidates of a job grouped by pipeline stage."""
    owned(db, Job, job_id, user, "Job")
    rows = db.execute(
        select(Application, ScreeningResult.overall_score, ScreeningResult.needs_review)
        .outerjoin(ScreeningResult, (ScreeningResult.job_id == Application.job_id)
                   & (ScreeningResult.candidate_id == Application.candidate_id))
        .where(Application.job_id == job_id)
        .order_by(ScreeningResult.overall_score.desc().nulls_last(), Application.created_at)).unique()
    return [{
        "candidate_id": a.candidate_id, "name": a.candidate.display_name, "headline": a.candidate.headline,
        "status": a.status, "status_changed_at": a.status_changed_at,
        "score": None if score is None else float(score), "needs_review": bool(review),
    } for a, score, review in rows]
