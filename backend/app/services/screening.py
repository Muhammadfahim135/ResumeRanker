"""Runs the matching engine and stores results, history and run statistics."""

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import (
    Application,
    Candidate,
    Job,
    ScreeningHistory,
    ScreeningResult,
    ScreeningRun,
    User,
)
from app.models.enums import ApplicationStatus, HistoryEvent
from app.nlp.matching import ENGINE_VERSION, SIGNALS, MatchResult, input_hash
from app.services import profiles


def screen(db: Session, job: Job, owner: User, candidate_ids: list[uuid.UUID],
           trigger: str = "manual") -> ScreeningRun:
    """Score candidates against a job. Never changes anyone's pipeline stage."""
    started = time.perf_counter()
    # Two runs of one job at the same time would both try to insert the same results.
    db.execute(text("select pg_advisory_xact_lock(hashtext(:job))"), {"job": str(job.id)})
    matcher = profiles.job_matcher(db, job, owner)
    run = ScreeningRun(job_id=job.id, owner_id=owner.id, trigger=trigger,
                       weights={k: round(v, 4) for k, v in matcher.weights.items()})
    db.add(run)
    db.flush()
    existing = {r.candidate_id: r for r in db.scalars(select(ScreeningResult).where(
        ScreeningResult.job_id == job.id, ScreeningResult.candidate_id.in_(candidate_ids)))}
    scores = []
    for candidate_id, resume in profiles.active_resumes(db, candidate_ids).items():
        profile = profiles.resume_profile(resume)
        match = matcher.match(profile)
        digest = input_hash(matcher.job, profile.data, matcher.weights)
        result = existing.get(candidate_id)
        unchanged = result is not None and result.input_hash == digest \
            and float(result.overall_score) == match.overall
        if result is None:
            result = ScreeningResult(job_id=job.id, candidate_id=candidate_id)
            db.add(result)
        _store(result, match, resume.id, run.id, digest)
        scores.append(match.overall)
        if not unchanged:
            db.add(ScreeningHistory(candidate_id=candidate_id, job_id=job.id, actor_id=owner.id,
                                    event=HistoryEvent.SCREENED, overall_score=match.overall))
    run.candidate_count = len(scores)
    run.average_score = round(sum(scores) / len(scores), 2) if scores else None
    run.status = "completed"
    run.duration_ms = round((time.perf_counter() - started) * 1000)
    run.completed_at = datetime.now(UTC)
    db.flush()
    return run


def _store(result: ScreeningResult, match: MatchResult, resume_id, run_id, digest: str) -> None:
    result.resume_id, result.run_id, result.input_hash = resume_id, run_id, digest
    result.overall_score = match.overall
    for key in SIGNALS:
        setattr(result, f"{key}_score", match.signal(key).score)
    result.weights = match.weights
    result.details = match.to_dict()
    result.needs_review = bool(match.review_reasons)
    result.engine_version = ENGINE_VERSION
    result.updated_at = datetime.now(UTC)


def job_candidate_ids(db: Session, job: Job, *, include_pool: bool) -> list[uuid.UUID]:
    if include_pool:
        query = select(Candidate.id).where(Candidate.owner_id == job.owner_id, Candidate.is_self.is_(False))
    else:
        query = select(Application.candidate_id).where(Application.job_id == job.id)
    return list(db.scalars(query))


def ensure_application(db: Session, candidate: Candidate, job: Job, actor_id: uuid.UUID,
                       status: ApplicationStatus = ApplicationStatus.NEW) -> Application:
    application = db.scalar(select(Application).where(
        Application.candidate_id == candidate.id, Application.job_id == job.id))
    if application is None:
        application = Application(candidate_id=candidate.id, job_id=job.id, status=status)
        db.add(application)
        db.add(ScreeningHistory(candidate_id=candidate.id, job_id=job.id, actor_id=actor_id,
                                event=HistoryEvent.STATUS_CHANGED, to_status=status))
        db.flush()
    elif application.status == ApplicationStatus.NEW and status == ApplicationStatus.RESUME_UPLOADED:
        change_status(db, application, status, actor_id)
    return application


def change_status(db: Session, application: Application, status: str, actor_id: uuid.UUID,
                  note: str | None = None) -> None:
    db.add(ScreeningHistory(candidate_id=application.candidate_id, job_id=application.job_id,
                            actor_id=actor_id, event=HistoryEvent.STATUS_CHANGED,
                            from_status=application.status, to_status=status, note=note))
    application.status = status
    application.status_changed_at = datetime.now(UTC)


def is_stale(result: ScreeningResult, job: Job, weights: dict) -> bool:
    """True when the job, the weights or the scoring rules changed after the score was calculated."""
    if job.criteria_changed_at > result.updated_at or result.engine_version != ENGINE_VERSION:
        return True
    total = sum(weights.get(k, 0) for k in SIGNALS) or 1
    return any(abs(result.weights.get(k, 0) - weights.get(k, 0) / total) > 0.001 for k in SIGNALS)


def rescreen_candidate(db: Session, candidate: Candidate, owner: User) -> int:
    """Refresh a candidate's existing results after their resume data changed."""
    jobs = db.scalars(select(Job).join(ScreeningResult, ScreeningResult.job_id == Job.id)
                      .where(ScreeningResult.candidate_id == candidate.id).order_by(Job.id)).unique().all()
    for job in jobs:
        screen(db, job, owner, [candidate.id], trigger="correction")
    return len(jobs)
