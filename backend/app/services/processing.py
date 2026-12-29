"""Background resume processing: extract, parse, identify the candidate, embed, screen.

The queue is the `resumes` table. A worker claims a row by moving it from "queued" to
"processing", so several workers or API processes never handle the same file twice, and anything
interrupted by a restart is picked up again at start-up.
"""

import hashlib
import logging
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Candidate, ExtractedSkill, Job, Resume, ResumeChunk, ResumeVersion, User
from app.models.enums import ApplicationStatus, ResumeStatus, VersionKind
from app.nlp import reader
from app.nlp.dates import total_months
from app.nlp.education import highest_level
from app.nlp.embeddings import embedder
from app.nlp.extraction import ExtractionError
from app.nlp.matching import build_chunks
from app.nlp.parser import missing_fields, parse_resume
from app.nlp.schema import ResumeData, SkillItem
from app.nlp.skills import skill_info
from app.services import audit, screening, skills, storage

logger = logging.getLogger("resumeranker.processing")
_CANDIDATE_LIMITS = {"full_name": 160, "email": 320, "phone": 60, "location": 160, "headline": 200, "summary": 4000}
_executor: ThreadPoolExecutor | None = None


def start() -> None:
    global _executor
    _executor = ThreadPoolExecutor(get_settings().processing_workers, thread_name_prefix="resume")
    with SessionLocal() as db:
        db.execute(update(Resume).where(Resume.status == ResumeStatus.PROCESSING)
                   .values(status=ResumeStatus.QUEUED))
        db.commit()
        waiting = list(db.scalars(select(Resume.id).where(Resume.status == ResumeStatus.QUEUED)))
    for resume_id in waiting:
        submit(resume_id)


def stop() -> None:
    if _executor:
        _executor.shutdown(wait=True, cancel_futures=True)
    reader.close_all()


def submit(resume_id: uuid.UUID) -> None:
    if _executor:
        _executor.submit(process, resume_id)
    else:  # scripts and tests run it directly
        process(resume_id)


def process(resume_id: uuid.UUID) -> None:
    started = time.perf_counter()
    with SessionLocal() as db:
        claimed = db.execute(
            update(Resume).where(Resume.id == resume_id, Resume.status == ResumeStatus.QUEUED)
            .values(status=ResumeStatus.PROCESSING).returning(Resume.id)).first()
        db.commit()
        if not claimed:
            return
        try:
            _process(db, db.get(Resume, resume_id))
            db.commit()
        except ExtractionError as exc:
            db.rollback()
            _fail(db, resume_id, str(exc))
        except Exception:
            logger.exception("Processing resume %s failed", resume_id)
            db.rollback()
            _fail(db, resume_id, "This file could not be processed. Try exporting it again as PDF, DOCX or TXT.")
        resume = db.get(Resume, resume_id)
        if resume is None:  # deleted while it was being processed
            return
        resume.processing_ms = round((time.perf_counter() - started) * 1000)
        resume.processed_at = datetime.now(UTC)
        db.commit()
        _finish_batch(db, resume)


def _fail(db: Session, resume_id: uuid.UUID, message: str) -> None:
    resume = db.get(Resume, resume_id)
    if resume:
        resume.status, resume.error = ResumeStatus.FAILED, message[:500]


def _process(db: Session, resume: Resume) -> None:
    document = reader.read_file(storage.load(resume.storage_key), resume.content_type)
    resume.raw_text, resume.page_count = document.text, document.page_count
    resume.ocr_used, resume.warnings = document.ocr_used, document.warnings
    normalised = re.sub(r"\W+", " ", document.text.lower()).strip()
    resume.text_hash = hashlib.sha256(normalised.encode()).hexdigest()
    data = parse_resume(document.text)
    # Embedding is the slow step; doing it here fills the cache before the owner lock is taken.
    embedder.encode([content for _, content in build_chunks(data)])

    # One at a time per owner, so two files for the same person never create two candidates.
    db.execute(text("select pg_advisory_xact_lock(hashtext(:owner))"), {"owner": str(resume.owner_id)})
    twin = db.scalar(select(Resume).where(
        Resume.owner_id == resume.owner_id, Resume.text_hash == resume.text_hash,
        Resume.id != resume.id, Resume.status == ResumeStatus.PARSED).limit(1))
    if twin:
        raise ExtractionError(f"Duplicate: the content is the same as {twin.original_filename}.")

    owner = db.get(User, resume.owner_id)
    candidate = _identify_candidate(db, resume, data, owner)
    resume.candidate_id = candidate.id
    store_version(db, resume, data, VersionKind.PARSED, None)
    sync_candidate(candidate, data)
    resume.status, resume.error = ResumeStatus.PARSED, None
    db.flush()

    job = db.get(Job, resume.target_job_id) if resume.target_job_id else None
    if job:
        screening.ensure_application(db, candidate, job, owner.id, ApplicationStatus.RESUME_UPLOADED)
        if owner.recruiter is None or owner.recruiter.preferences.get("auto_screen", True):
            screening.screen(db, job, owner, [candidate.id], trigger="upload")


def _identify_candidate(db: Session, resume: Resume, data: ResumeData, owner: User) -> Candidate:
    if resume.candidate_id:  # uploaded for a known candidate
        return db.get(Candidate, resume.candidate_id)
    others = select(Candidate).where(Candidate.owner_id == owner.id, Candidate.is_self.is_(False))
    if data.email:
        known = db.scalar(others.where(func.lower(Candidate.email) == data.email.lower()).limit(1))
        if known:
            return known
    # Same name or phone with another email address: keep both and point it out.
    clues = []
    if data.full_name:
        clues.append(func.lower(Candidate.full_name) == data.full_name.lower())
    if data.phone:
        clues.append(Candidate.phone == data.phone)
    if clues:
        similar = db.scalar(select(Resume).join(Candidate).where(
            Candidate.owner_id == owner.id, Resume.status == ResumeStatus.PARSED, or_(*clues)).limit(1))
        if similar:
            resume.similar_to_id = similar.id
            resume.warnings = [*resume.warnings, "Another candidate has the same name or phone number."]
    candidate = Candidate(owner_id=owner.id)
    db.add(candidate)
    db.flush()
    return candidate


def store_version(db: Session, resume: Resume, data: ResumeData, kind: VersionKind,
                  author_id: uuid.UUID | None) -> ResumeVersion:
    """Save structured data as a new version and refresh the skills and passages built from it."""
    data.missing = missing_fields(data)
    last = db.scalar(select(func.max(ResumeVersion.version_no)).where(ResumeVersion.resume_id == resume.id))
    version = ResumeVersion(resume_id=resume.id, version_no=(last or 0) + 1, kind=kind,
                            data=data.model_dump(), created_by_id=author_id)
    db.add(version)
    if kind != VersionKind.IMPROVED:
        catalogue = skills.resolve(db, [s.name for s in data.skills])
        items = {s.name: s for s in data.skills}
        db.query(ExtractedSkill).filter_by(resume_id=resume.id).delete()
        db.query(ResumeChunk).filter_by(resume_id=resume.id).delete()
        for name, row in catalogue.items():
            item = items.get(name) or SkillItem(name=name)
            db.add(ExtractedSkill(resume_id=resume.id, skill_id=row.id, confidence=item.confidence,
                                  sections=item.sections, evidence=(item.evidence or "")[:300] or None))
        chunks = build_chunks(data)
        vectors = embedder.encode([content for _, content in chunks])
        for i, (section, content) in enumerate(chunks):
            db.add(ResumeChunk(resume_id=resume.id, position=i, section=section, content=content,
                               embedding=None if vectors is None else vectors[i]))
    db.flush()
    db.expire(resume, ["versions", "skills", "chunks"])
    return version


def sync_candidate(candidate: Candidate, data: ResumeData) -> None:
    """Copy the resume's headline facts to the candidate. People who manage their own profile keep
    what they typed; the resume only fills gaps."""
    for field, limit in _CANDIDATE_LIMITS.items():
        value = getattr(data, field)
        if value and not (candidate.is_self and getattr(candidate, field)):
            setattr(candidate, field, value[:limit])
    candidate.links = data.links or candidate.links or []
    candidate.total_experience_months = total_months(data.experience)
    candidate.education_level = highest_level([e.level for e in data.education])


def apply_correction(db: Session, resume: Resume, data: ResumeData, user: User) -> int:
    """Save a person's corrections and refresh affected scores. Returns how many were refreshed."""
    for skill in data.skills:
        skill.category, skill.kind = skill_info(skill.name)
    store_version(db, resume, data, VersionKind.CORRECTED, user.id)
    candidate = resume.candidate
    was_self, candidate.is_self = candidate.is_self, False  # an explicit edit overrides everything
    sync_candidate(candidate, data)
    candidate.is_self = was_self
    db.flush()
    return screening.rescreen_candidate(db, candidate, user)


def _finish_batch(db: Session, resume: Resume) -> None:
    """Notify the uploader once, when the last file of an upload is done."""
    db.execute(text("select pg_advisory_xact_lock(hashtext(:batch))"), {"batch": str(resume.batch_id)})
    counts = dict(db.execute(select(Resume.status, func.count()).where(Resume.batch_id == resume.batch_id)
                             .group_by(Resume.status)).all())
    waiting = counts.get(ResumeStatus.QUEUED, 0) + counts.get(ResumeStatus.PROCESSING, 0)
    if waiting == 0 and _is_last(db, resume):
        parsed, failed = counts.get(ResumeStatus.PARSED, 0), counts.get(ResumeStatus.FAILED, 0)
        owner = db.get(User, resume.owner_id)
        wants = owner.recruiter is None or owner.recruiter.preferences.get("notify_on_processing", True)
        if wants:
            title = f"{parsed} resume{'' if parsed == 1 else 's'} processed"
            if failed:
                title += f", {failed} could not be read"
            link = f"/jobs/{resume.target_job_id}/ranking" if resume.target_job_id else "/resumes"
            audit.notify(db, owner.id, "batch_processed", title,
                         "Results are ready to review.", link if owner.recruiter else "/my/resumes")
    db.commit()


def _is_last(db: Session, resume: Resume) -> bool:
    latest = db.scalar(select(Resume.id).where(Resume.batch_id == resume.batch_id)
                       .order_by(Resume.processed_at.desc().nulls_last(), Resume.id).limit(1))
    return latest == resume.id
