"""Resume analysis, improvement suggestions and interview questions."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.ai import analysis as analysis_engine
from app.ai import improver, interview
from app.api.deps import DB, IP, Member, RecruiterUser, owned
from app.api.v1.resumes import _parsed
from app.core.errors import AppError, Conflict, NotFound
from app.core.rate_limit import rate_limit
from app.models import Candidate, InterviewQuestion, Job, ResumeAnalysis, User
from app.models.enums import RoleName, VersionKind
from app.schemas.common import Message
from app.services import audit, processing, profiles

analysis = APIRouter(prefix="/analysis", tags=["Resume Analysis"])
improvement = APIRouter(prefix="/improvement", tags=["Resume Improvement"])
interviews = APIRouter(prefix="/interview-questions", tags=["Interview Questions"])


class TargetIn(BaseModel):
    """Compare with one of the recruiter's jobs, or (for candidates) with a pasted description."""

    job_id: uuid.UUID | None = None
    job_title: str | None = Field(None, max_length=160)
    job_text: str | None = Field(None, max_length=20000)


def _match(db, user: User, resume, target: TargetIn):
    """(match or None, job title or None)"""
    if target.job_id and user.role_name == RoleName.RECRUITER:
        job = owned(db, Job, target.job_id, user, "Job")
        return profiles.job_matcher(db, job, user).match(profiles.resume_profile(resume)), job.title
    if target.job_text and len(target.job_text.strip()) >= 40:
        matcher = profiles.matcher_from_text(db, target.job_title or "the job", target.job_text)
        return matcher.match(profiles.resume_profile(resume)), target.job_title or "the pasted job"
    return None, None


def _save(db, resume, target: TargetIn, kind: str, engine: str, result: dict) -> dict:
    record = ResumeAnalysis(resume_id=resume.id, job_id=target.job_id, kind=kind, engine=engine, result=result)
    db.add(record)
    db.commit()
    return _out(record)


def _out(record: ResumeAnalysis) -> dict:
    return {"id": record.id, "resume_id": record.resume_id, "job_id": record.job_id, "engine": record.engine,
            "created_at": record.created_at, "result": record.result}


def _latest(db, resume_id, kind: str, job_id) -> dict | None:
    query = select(ResumeAnalysis).where(ResumeAnalysis.resume_id == resume_id, ResumeAnalysis.kind == kind)
    if job_id:
        query = query.where(ResumeAnalysis.job_id == job_id)
    else:
        query = query.where(ResumeAnalysis.job_id.is_(None))
    record = db.scalar(query.order_by(ResumeAnalysis.created_at.desc()).limit(1))
    return _out(record) if record else None


@analysis.post("/resumes/{resume_id}")
def run_analysis(resume_id: uuid.UUID, body: TargetIn, user: Member, db: DB):
    """Ten areas, each a list of concrete checks with evidence and advice."""
    resume = _parsed(db, resume_id, user)
    match, title = _match(db, user, resume, body)
    result = analysis_engine.analyse(profiles.resume_data(resume), resume.raw_text or "", resume.page_count,
                                     match, title)
    if match:
        result["match"] = {"overall_score": match.overall, "summary": match.summary, "job_title": title,
                           "signals": [{"key": s.key, "label": s.label, "score": s.score, "weight": s.weight,
                                        "explanation": s.explanation} for s in match.signals]}
    return _save(db, resume, body, "analysis", "built-in", result)


@analysis.get("/resumes/{resume_id}")
def latest_analysis(resume_id: uuid.UUID, user: Member, db: DB, job_id: uuid.UUID | None = None):
    """The latest saved analysis."""
    _parsed(db, resume_id, user)
    return _latest(db, resume_id, "analysis", job_id)


# --- Improvement -------------------------------------------------------------------------------


@improvement.post("/resumes/{resume_id}", dependencies=[Depends(rate_limit("improve", 20, 60))])
def suggest(resume_id: uuid.UUID, body: TargetIn, user: Member, db: DB):
    """Suggestions that keep to the facts in the resume. Nothing is applied automatically."""
    resume = _parsed(db, resume_id, user)
    match, title = _match(db, user, resume, body)
    result = improver.improve(profiles.resume_data(resume), match, title)
    return _save(db, resume, body, "improvement", result["engine"], result)


@improvement.get("/resumes/{resume_id}")
def latest_suggestions(resume_id: uuid.UUID, user: Member, db: DB, job_id: uuid.UUID | None = None):
    """The latest saved suggestions."""
    _parsed(db, resume_id, user)
    return _latest(db, resume_id, "improvement", job_id)


class BulletEdit(BaseModel):
    index: int = Field(ge=0)
    text: str = Field(min_length=3, max_length=2000)


class ApplyIn(BaseModel):
    summary: str | None = Field(None, max_length=4000)
    bullets: list[BulletEdit] = Field(default_factory=list, max_length=500)


@improvement.post("/resumes/{resume_id}/apply", status_code=201)
def apply(resume_id: uuid.UUID, body: ApplyIn, user: Member, db: DB, ip: IP):
    """Save accepted suggestions as a separate draft. The factual version and scores stay as they are."""
    resume = _parsed(db, resume_id, user)
    data = profiles.resume_data(resume)
    edits = {b.index: b.text for b in body.bullets}
    if any(improver.PLACEHOLDER in text for text in edits.values()):
        raise AppError("Replace the placeholder in each accepted point with a real result, or remove it.")
    if body.summary is None and not edits:
        raise AppError("Accept at least one suggestion first.")
    if body.summary is not None:
        data.summary = body.summary
    position = 0
    for role in data.experience:
        for i in range(len(role.highlights)):
            role.highlights[i] = edits.get(position, role.highlights[i])
            position += 1
    version = processing.store_version(db, resume, data, VersionKind.IMPROVED, user.id)
    audit.record(db, "resume.improved", actor_id=user.id, entity_type="candidate", entity_id=resume.candidate_id,
                 label=resume.candidate.display_name, ip=ip)
    db.commit()
    return {"version_id": version.id, "version_no": version.version_no}


# --- Interview questions -----------------------------------------------------------------------


class QuestionsIn(BaseModel):
    candidate_id: uuid.UUID
    job_id: uuid.UUID
    categories: list[Literal["technical", "hr", "behavioral", "scenario", "project"]] = Field(
        default_factory=lambda: list(interview.CATEGORIES), min_length=1)


def _question_out(q: InterviewQuestion) -> dict:
    return {"id": q.id, "category": q.category, "difficulty": q.difficulty, "question": q.question,
            "based_on": q.based_on, "evaluation_criteria": q.evaluation_criteria,
            "answer_guidance": q.answer_guidance, "engine": q.engine}


def _questions(db, candidate_id, job_id) -> list[InterviewQuestion]:
    return list(db.scalars(select(InterviewQuestion).where(
        InterviewQuestion.candidate_id == candidate_id, InterviewQuestion.job_id == job_id)
        .order_by(InterviewQuestion.position)))


@interviews.post("", dependencies=[Depends(rate_limit("interview", 20, 60))])
def generate(body: QuestionsIn, user: RecruiterUser, db: DB):
    """Write questions from this resume and job. Replaces earlier ones in the chosen categories."""
    candidate = owned(db, Candidate, body.candidate_id, user, "Candidate")
    job = owned(db, Job, body.job_id, user, "Job")
    resume = profiles.active_resume(db, candidate)
    if resume is None:
        raise Conflict("This candidate has no readable resume yet.")
    match = profiles.job_matcher(db, job, user).match(profiles.resume_profile(resume))
    questions, engine, notice = interview.generate_questions(
        profiles.resume_data(resume), profiles.job_profile(job), match, body.categories)
    db.execute(delete(InterviewQuestion).where(
        InterviewQuestion.candidate_id == candidate.id, InterviewQuestion.job_id == job.id,
        InterviewQuestion.category.in_(body.categories)))
    order = {c: i for i, c in enumerate(interview.CATEGORIES)}
    for i, question in enumerate(questions):
        db.add(InterviewQuestion(candidate_id=candidate.id, job_id=job.id, engine=engine,
                                 position=order[question["category"]] * 100 + i, **question))
    db.commit()
    return {"engine": engine, "notice": notice,
            "questions": [_question_out(q) for q in _questions(db, candidate.id, job.id)]}


@interviews.get("")
def list_questions(user: RecruiterUser, db: DB, candidate_id: uuid.UUID = Query(), job_id: uuid.UUID = Query()):
    """Saved questions for a candidate and job."""
    owned(db, Candidate, candidate_id, user, "Candidate")
    owned(db, Job, job_id, user, "Job")
    questions = [_question_out(q) for q in _questions(db, candidate_id, job_id)]
    return {"engine": questions[0]["engine"] if questions else None, "notice": None, "questions": questions}


@interviews.delete("/{question_id}", response_model=Message)
def delete_question(question_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Delete one question."""
    question = db.get(InterviewQuestion, question_id)
    if question is None:
        raise NotFound("Question not found.")
    owned(db, Candidate, question.candidate_id, user, "Candidate")
    db.delete(question)
    db.commit()
    return Message(message="Question removed.")
