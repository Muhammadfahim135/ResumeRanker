"""Converts database records into the plain inputs of the matching engine."""

import re

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Candidate, Job, JobRequirement, Resume, User
from app.models.enums import ResumeStatus, SkillImportance
from app.nlp.advert import read_advert
from app.nlp.embeddings import embedder
from app.nlp.matching import JobMatcher, JobProfile, ResumeProfile, build_chunks, build_resume_profile
from app.nlp.parser import stated_years
from app.nlp.schema import ResumeData
from app.services import platform


def job_profile(job: Job) -> JobProfile:
    return JobProfile(
        title=job.title, description=job.description,
        responsibilities=tuple(job.responsibilities), qualifications=tuple(job.qualifications),
        required_skills=tuple(sorted(job.skill_names(SkillImportance.REQUIRED))),
        preferred_skills=tuple(sorted(job.skill_names(SkillImportance.PREFERRED))),
        min_years=float(job.min_years or 0), education_level=job.education_level,
        education_fields=tuple(job.education_fields),
    )


def sync_requirements(db: Session, job: Job) -> None:
    """Store the job's requirement statements with their embeddings."""
    statements = job_profile(job).requirements()
    vectors = embedder.encode(statements)
    job.requirements = [
        JobRequirement(position=i, content=text, embedding=None if vectors is None else vectors[i])
        for i, text in enumerate(statements)
    ]


def weights_for(db: Session, job: Job, owner: User) -> dict:
    """The job's own weights, else the recruiter's defaults, else the platform's."""
    preferences = owner.recruiter.preferences if owner.recruiter else {}
    return job.weights or preferences.get("weights") or platform.load(db).default_weights.model_dump()


def job_matcher(db: Session, job: Job, owner: User) -> JobMatcher:
    profile = job_profile(job)
    rows = job.requirements
    vectors = None
    if [r.content for r in rows] == profile.requirements() and all(r.embedding is not None for r in rows):
        vectors = np.array([r.embedding for r in rows], dtype=np.float32)
    return JobMatcher(profile, weights_for(db, job, owner), requirement_vectors=vectors)


def resume_data(resume: Resume) -> ResumeData:
    return ResumeData.model_validate(resume.current_version.data)


def resume_profile(resume: Resume) -> ResumeProfile:
    data = resume_data(resume)
    chunks = build_chunks(data)
    stored = sorted(resume.chunks, key=lambda c: c.position)
    vectors = None
    if [(c.section, c.content) for c in stored] == chunks and all(c.embedding is not None for c in stored):
        vectors = np.array([c.embedding for c in stored], dtype=np.float32).reshape(len(chunks), -1)
    return build_resume_profile(data, ocr_used=resume.ocr_used, vectors=vectors,
                                stated_years=stated_years(resume.raw_text or ""))


def active_resumes(db: Session, candidate_ids) -> dict:
    """candidate id -> latest successfully parsed resume, with what scoring needs loaded."""
    rows = db.scalars(
        select(Resume)
        .where(Resume.candidate_id.in_(candidate_ids), Resume.status == ResumeStatus.PARSED)
        .options(selectinload(Resume.versions), selectinload(Resume.chunks), selectinload(Resume.candidate))
        .order_by(Resume.created_at))
    return {resume.candidate_id: resume for resume in rows}


def active_resume(db: Session, candidate: Candidate) -> Resume | None:
    return active_resumes(db, [candidate.id]).get(candidate.id)


def matcher_from_text(db: Session, title: str, text: str) -> JobMatcher:
    """A matcher for a pasted job description. Criteria and skills are read from the text."""
    advert = read_advert(text)
    statements = (*advert.responsibilities, *advert.qualifications)
    if not statements:  # an advert without headings: every sentence can be a requirement
        lines = (re.sub(r"^\W+", "", line).strip() for line in text.splitlines())
        statements = tuple(line for line in lines if 3 <= len(line.split()) <= 60)
    profile = JobProfile(
        title=title, description=text, qualifications=tuple(statements[:30]),
        required_skills=tuple(advert.required_skills), preferred_skills=tuple(advert.preferred_skills),
        min_years=advert.min_years, education_level=advert.education_level,
        education_fields=tuple(advert.education_fields))
    return JobMatcher(profile, platform.load(db).default_weights.model_dump())
