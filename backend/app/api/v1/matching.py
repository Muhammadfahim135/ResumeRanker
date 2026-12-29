"""Semantic matching, candidate ranking, multi-job matching, skill gap and comparison."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import Numeric, cast, func, insert, select, text
from sqlalchemy.dialects.postgresql import JSONPATH

from app.api.deps import DB, IP, RecruiterUser, owned
from app.core.errors import AppError, Conflict
from app.core.rate_limit import rate_limit
from app.models import (
    Application,
    Candidate,
    CandidateComparison,
    Job,
    ScreeningResult,
    ScreeningRun,
    comparison_members,
)
from app.models.enums import EDUCATION_RANK, EducationLevel, JobStatus
from app.schemas.common import Message, Page
from app.services import audit, insights, profiles, screening

ranking = APIRouter(prefix="/screening", tags=["Candidate Ranking"])
semantic = APIRouter(prefix="/matching", tags=["Semantic Matching"])
gap = APIRouter(prefix="/skill-gap", tags=["Skill Gap Analysis"])
comparison = APIRouter(prefix="/comparisons", tags=["Candidate Comparison"])


RELEVANT_YEARS = cast('$.signals[*] ? (@.key == "experience").details.relevant_years', JSONPATH)


class RunIn(BaseModel):
    include_pool: bool = Field(False, description="Also score candidates who are not in this job's pipeline")
    candidate_ids: list[uuid.UUID] | None = Field(None, max_length=500)


def run_out(run: ScreeningRun) -> dict:
    return {"id": run.id, "job_id": run.job_id, "job_title": run.job.title, "trigger": run.trigger,
            "status": run.status, "candidate_count": run.candidate_count,
            "average_score": None if run.average_score is None else float(run.average_score),
            "duration_ms": run.duration_ms, "weights": run.weights, "created_at": run.created_at}


def result_out(result: ScreeningResult, *, rank: int | None = None, application: Application | None = None,
               stale: bool = False, full: bool = False) -> dict:
    details, candidate = result.details, result.candidate
    output = {
        "candidate_id": candidate.id, "name": candidate.display_name, "headline": candidate.headline,
        "location": candidate.location, "resume_id": result.resume_id, "rank": rank,
        "overall_score": float(result.overall_score),
        "scores": {k: None if (v := getattr(result, f"{k}_score")) is None else float(v)
                   for k in ("keyword", "semantic", "skills", "experience", "education")},
        "weights": result.weights, "matched_skills": [m["name"] for m in details["matched_skills"]],
        "missing_required": [m["name"] for m in details["missing_required"]],
        "relevant_years": next(s for s in details["signals"] if s["key"] == "experience")["details"].get("relevant_years"),
        "listed_only": [m["name"] for m in details["matched_skills"] if not m.get("shown", True)],
        "education_level": candidate.education_level,
        "summary": details["summary"], "needs_review": result.needs_review,
        "review_reasons": details["review_reasons"], "status": application.status if application else None,
        "is_stale": stale, "engine_version": result.engine_version, "screened_at": result.updated_at,
    }
    if full:
        output["details"] = details
    return output


@ranking.post("/jobs/{job_id}/run", dependencies=[Depends(rate_limit("screen", 30, 60))])
def run_screening(job_id: uuid.UUID, body: RunIn, user: RecruiterUser, db: DB, ip: IP):
    """Score candidates against a job with the current criteria and weights."""
    job = owned(db, Job, job_id, user, "Job")
    if body.candidate_ids is not None:
        ids = list(db.scalars(select(Candidate.id).where(
            Candidate.id.in_(body.candidate_ids), Candidate.owner_id == user.id)))
    else:
        ids = screening.job_candidate_ids(db, job, include_pool=body.include_pool)
    if not ids:
        raise Conflict("There are no candidates to screen. Upload resumes for this job first.")
    run = screening.screen(db, job, user, ids)
    if not run.candidate_count:
        raise Conflict("None of these candidates has a readable resume yet.")
    audit.record(db, "screening.run", actor_id=user.id, entity_type="job", entity_id=job.id, label=job.title,
                 ip=ip, candidates=run.candidate_count)
    db.commit()
    return run_out(run)


@ranking.get("/jobs/{job_id}/ranking")
def get_ranking(
    job_id: uuid.UUID, user: RecruiterUser, db: DB, q: str = "", status: str | None = None,
    min_score: float = Query(0, ge=0, le=100), needs_review: bool | None = None,
    pool: bool = Query(True, description="Include scored candidates outside the pipeline"),
    skill: list[str] = Query([], max_length=10, description="Only candidates who show all of these job skills"),
    min_years: float = Query(0, ge=0, le=50, description="Relevant years"),
    education: EducationLevel | None = Query(None, description="At least this level"),
    sort: Literal["overall", "keyword", "semantic", "skills", "experience", "education", "years", "name"] = "overall",
    page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
):
    """Candidates ordered by score. The rank always refers to the overall score of the whole list."""
    job = owned(db, Job, job_id, user, "Job")
    position = func.rank().over(order_by=ScreeningResult.overall_score.desc()).label("position")
    base = (select(ScreeningResult.id, position)
            .outerjoin(Application, (Application.job_id == ScreeningResult.job_id)
                       & (Application.candidate_id == ScreeningResult.candidate_id))
            .where(ScreeningResult.job_id == job_id))
    if not pool:
        base = base.where(Application.id.is_not(None))
    ranked = base.subquery()
    query = (select(ScreeningResult, Application, ranked.c.position)
             .join(ranked, ranked.c.id == ScreeningResult.id)
             .join(Candidate, Candidate.id == ScreeningResult.candidate_id)
             .outerjoin(Application, (Application.job_id == ScreeningResult.job_id)
                        & (Application.candidate_id == ScreeningResult.candidate_id))
             .where(ScreeningResult.overall_score >= min_score))
    if q:
        query = query.where(Candidate.full_name.icontains(q, autoescape=True)
                            | Candidate.headline.icontains(q, autoescape=True))
    if status:
        query = query.where(Application.status == status)
    if needs_review is not None:
        query = query.where(ScreeningResult.needs_review.is_(needs_review))
    for name in skill:
        query = query.where(ScreeningResult.details["matched_skills"].contains([{"name": name}]))
    years = cast(func.jsonb_path_query_first(ScreeningResult.details, RELEVANT_YEARS).op("#>>")(text("'{}'")), Numeric)
    if min_years:
        query = query.where(years >= min_years)
    if education:
        enough = [level for level, rank in EDUCATION_RANK.items() if rank >= EDUCATION_RANK[education]]
        query = query.where(Candidate.education_level.in_(enough))
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(ScreeningResult.id).subquery()))
    if sort == "name":
        order = func.lower(Candidate.full_name).asc().nulls_last()
    else:
        order = (years if sort == "years" else getattr(ScreeningResult, f"{sort}_score")).desc().nulls_last()
    rows = db.execute(query.order_by(order, ranked.c.position, Candidate.full_name, Candidate.id)
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    weights = profiles.weights_for(db, job, user)
    unscored = db.scalar(select(func.count()).select_from(Application).where(
        Application.job_id == job_id, ~select(ScreeningResult.id).where(
            ScreeningResult.job_id == job_id, ScreeningResult.candidate_id == Application.candidate_id).exists()))
    any_stale = any(screening.is_stale(r, job, weights) for r, _, _ in rows)
    return {"items": [result_out(r, rank=p, application=a, stale=screening.is_stale(r, job, weights))
                      for r, a, p in rows],
            "total": total, "page": page, "page_size": page_size, "weights": weights,
            "unscored": unscored, "is_stale": any_stale}


@ranking.get("/jobs/{job_id}/candidates/{candidate_id}")
def get_result(job_id: uuid.UUID, candidate_id: uuid.UUID, user: RecruiterUser, db: DB):
    """The full explanation of one score: every signal, its evidence and its contribution."""
    job = owned(db, Job, job_id, user, "Job")
    owned(db, Candidate, candidate_id, user, "Candidate")
    result, application = insights.result_for(db, job, candidate_id, user)
    return result_out(result, application=application, full=True,
                      stale=screening.is_stale(result, job, profiles.weights_for(db, job, user)))


@ranking.get("/runs", response_model=Page[dict])
def list_runs(user: RecruiterUser, db: DB, job_id: uuid.UUID | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """Past screening runs."""
    query = select(ScreeningRun).where(ScreeningRun.owner_id == user.id)
    if job_id:
        query = query.where(ScreeningRun.job_id == job_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(ScreeningRun.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return Page(items=[run_out(r) for r in rows], total=total, page=page, page_size=page_size)


# --- Semantic matching -------------------------------------------------------------------------


@semantic.get("/candidates/{candidate_id}/jobs")
def match_jobs(candidate_id: uuid.UUID, user: RecruiterUser, db: DB, status: JobStatus | None = JobStatus.OPEN):
    """Score one candidate against every job (open ones by default). Nothing is stored."""
    candidate = owned(db, Candidate, candidate_id, user, "Candidate")
    return insights.match_jobs(db, candidate, user, status)


@semantic.get("/search", dependencies=[Depends(rate_limit("search", 60, 60))])
def semantic_search(user: RecruiterUser, db: DB, q: str = Query(min_length=2, max_length=300),
                    limit: int = Query(10, ge=1, le=50)):
    """Find candidates whose resumes describe something similar in meaning to the query."""
    return insights.semantic_search(db, user, q, limit)


@gap.get("")
def skill_gap(candidate_id: uuid.UUID, job_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Matching, missing and additional skills, coverage per category and what to develop."""
    job = owned(db, Job, job_id, user, "Job")
    owned(db, Candidate, candidate_id, user, "Candidate")
    result, _ = insights.result_for(db, job, candidate_id, user)
    return {"candidate": {"id": candidate_id, "name": result.candidate.display_name},
            "job": {"id": job.id, "title": job.title},
            **insights.skill_gap(result.details)}


# --- Comparison --------------------------------------------------------------------------------


class CompareIn(BaseModel):
    candidate_ids: list[uuid.UUID] = Field(min_length=2, max_length=5)
    job_id: uuid.UUID | None = None
    name: str | None = Field(None, max_length=160)


@comparison.post("/preview")
def preview(body: CompareIn, user: RecruiterUser, db: DB):
    """Compare candidates side by side without saving."""
    return _compare(db, user, body.candidate_ids, body.job_id)


def _compare(db, user, candidate_ids, job_id) -> dict:
    unique = list(dict.fromkeys(candidate_ids))
    if len(unique) < 2:
        raise AppError("Choose at least two different candidates.")
    candidates = [owned(db, Candidate, c, user, "Candidate") for c in unique]
    job = owned(db, Job, job_id, user, "Job") if job_id else None
    output = insights.compare(db, candidates, job, user)
    db.commit()
    return output


@comparison.post("", status_code=201)
def save_comparison(body: CompareIn, user: RecruiterUser, db: DB):
    """Save a comparison of two to five candidates."""
    data = _compare(db, user, body.candidate_ids, body.job_id)
    names = [c["name"] for c in data["candidates"]]
    record = CandidateComparison(owner_id=user.id, job_id=body.job_id, name=body.name or " vs ".join(names)[:160])
    db.add(record)
    db.flush()
    db.execute(insert(comparison_members), [
        {"comparison_id": record.id, "candidate_id": c["id"], "position": i}
        for i, c in enumerate(data["candidates"])])
    db.commit()
    return {"id": record.id, "name": record.name, **data}


@comparison.get("")
def list_comparisons(user: RecruiterUser, db: DB):
    """Saved comparisons."""
    rows = db.scalars(select(CandidateComparison).where(CandidateComparison.owner_id == user.id)
                      .order_by(CandidateComparison.created_at.desc()).limit(50))
    return [{"id": r.id, "name": r.name, "job": r.job and {"id": r.job.id, "title": r.job.title},
             "candidates": [{"id": c.id, "name": c.display_name} for c in r.members], "created_at": r.created_at}
            for r in rows]


@comparison.get("/{comparison_id}")
def get_comparison(comparison_id: uuid.UUID, user: RecruiterUser, db: DB):
    """A saved comparison, calculated again from current data."""
    record = owned(db, CandidateComparison, comparison_id, user, "Comparison")
    ids = list(db.scalars(select(comparison_members.c.candidate_id)
                          .where(comparison_members.c.comparison_id == record.id)
                          .order_by(comparison_members.c.position)))
    return {"id": record.id, "name": record.name, **_compare(db, user, ids, record.job_id)}


@comparison.delete("/{comparison_id}", response_model=Message)
def delete_comparison(comparison_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Delete a saved comparison."""
    db.delete(owned(db, CandidateComparison, comparison_id, user, "Comparison"))
    db.commit()
    return Message(message="The comparison has been deleted.")
