"""Fills an empty installation with demo accounts, jobs and the sample resumes.

The resumes go through the real pipeline: storage, extraction, parsing, embedding and scoring.
Only the dates (spread over six weeks) and a few pipeline stages are set here, so that charts have
something to show. Running it again changes nothing.
"""

import hashlib
import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Application, Candidate, Job, Resume, ScreeningHistory, User
from app.models.enums import ApplicationStatus, HistoryEvent
from app.nlp.extraction import detect_type
from app.schemas.jobs import JobIn
from app.services import accounts, jobs, processing, screening, skills, storage

SAMPLES = Path(__file__).resolve().parents[2] / "sample_data"
ACCOUNTS = [
    ("admin@example.com", "Morgan Ellis", "admin", None),
    ("recruiter@example.com", "Jordan Blake", "recruiter", "Northwind Talent"),
    ("candidate@example.com", "Priya Nair", "candidate", None),
]
# Sample file -> the job (by position in jobs.json) it was sent for.
APPLIED = {
    "amara_okafor.pdf": 0, "ethan_brooks_scanned.pdf": 0, "lucas_ferreira.docx": 0, "omar_haddad.pdf": 0,
    "tomasz_kowalski.pdf": 0, "daniel_reyes.docx": 1, "priya_nair.pdf": 1, "sofia_rossi.pdf": 1,
    "fatima_siddiqui.pdf": 2, "mei_lin_zhou.pdf": 2, "samuel_wright.docx": 2, "hannah_schmidt.pdf": 3,
    "grace_mbeki.docx": 3,
}
STAGES = {
    "amara_okafor.pdf": [ApplicationStatus.UNDER_REVIEW, ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW],
    "ethan_brooks_scanned.pdf": [ApplicationStatus.UNDER_REVIEW],
    "daniel_reyes.docx": [ApplicationStatus.UNDER_REVIEW, ApplicationStatus.SHORTLISTED],
    "priya_nair.pdf": [ApplicationStatus.SHORTLISTED],
    "fatima_siddiqui.pdf": [ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW],
    "mei_lin_zhou.pdf": [ApplicationStatus.UNDER_REVIEW],
    "hannah_schmidt.pdf": [ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW, ApplicationStatus.SELECTED],
    "lucas_ferreira.docx": [ApplicationStatus.ON_HOLD],
}


def _upload(db, owner: User, path: Path, job_id=None, candidate_id=None) -> uuid.UUID:
    data = path.read_bytes()
    resume = Resume(owner_id=owner.id, candidate_id=candidate_id, target_job_id=job_id, batch_id=uuid.uuid4(),
                    original_filename=path.name, storage_key=storage.save(data), content_type=detect_type(data, path.name),
                    size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    db.add(resume)
    db.commit()
    processing.process(resume.id)
    return resume.id


def run() -> None:
    settings = get_settings()
    if settings.environment == "production":
        raise SystemExit("Demo data is not available in production.")
    if not settings.demo_password:
        raise SystemExit("Set DEMO_PASSWORD in .env first.")
    if not (SAMPLES / "jobs.json").exists():
        raise SystemExit("Run `python -m scripts.make_samples` first.")
    with SessionLocal() as db:
        skills.sync_taxonomy(db)
        for email, name, role, company in ACCOUNTS:
            if not accounts.find_by_email(db, email):
                accounts.create_user(db, email=email, password=settings.demo_password, full_name=name, role=role,
                                     company=company, verified=True)
        db.commit()
        recruiter = accounts.find_by_email(db, "recruiter@example.com")
        if db.scalar(select(Job.id).where(Job.owner_id == recruiter.id).limit(1)):
            print("Demo data already exists; nothing changed.")
            return
        now, dice, created = datetime.now(UTC), random.Random(7), []  # noqa: S311  fixed dates, not secrets
        for i, item in enumerate(json.loads((SAMPLES / "jobs.json").read_text(encoding="utf-8"))):
            body = JobIn(**item)
            job = Job(owner_id=recruiter.id, title=body.title, description=body.description)
            db.add(job)
            db.flush()
            jobs.apply(db, job, body)
            job.created_at = now - timedelta(days=46 - 3 * i)
            created.append(job)
        db.commit()
        for i, (filename, position) in enumerate(APPLIED.items()):
            job = created[position]
            resume_id = _upload(db, recruiter, SAMPLES / "resumes" / filename, job.id)
            db.expire_all()
            resume = db.get(Resume, resume_id)
            if resume.candidate_id is None:
                print(f"{filename}: {resume.error}")
                continue
            applied = now - timedelta(days=dice.randint(6, 38), hours=dice.randint(0, 9))
            _backdate(db, resume, job, applied)
            application = db.scalar(select(Application).where(
                Application.candidate_id == resume.candidate_id, Application.job_id == job.id))
            for step, stage in enumerate(STAGES.get(filename, []), 1):
                screening.change_status(db, application, stage, recruiter.id)
                db.flush()
                moved = min(applied + timedelta(days=2 * step), now)
                application.status_changed_at = moved
                db.execute(update(ScreeningHistory).where(
                    ScreeningHistory.candidate_id == resume.candidate_id, ScreeningHistory.to_status == stage)
                    .values(created_at=moved))
            db.commit()
            print(f"Processed {filename} ({i + 1} of {len(APPLIED)})")
        person = accounts.find_by_email(db, "candidate@example.com")
        own = db.scalar(select(Candidate).where(Candidate.owner_id == person.id))
        _upload(db, person, SAMPLES / "resumes" / "priya_nair.pdf", candidate_id=own.id)
        print("Demo data is ready. Sign in as recruiter@example.com, admin@example.com or candidate@example.com "
              "with DEMO_PASSWORD from .env.")


def _backdate(db, resume: Resume, job: Job, applied: datetime) -> None:
    resume.created_at = applied
    resume.processed_at = applied
    db.execute(update(Candidate).where(Candidate.id == resume.candidate_id).values(created_at=applied))
    db.execute(update(Application).where(
        Application.candidate_id == resume.candidate_id, Application.job_id == job.id)
        .values(created_at=applied, status_changed_at=applied))
    db.execute(update(ScreeningHistory).where(ScreeningHistory.candidate_id == resume.candidate_id,
                                              ScreeningHistory.event.in_(list(HistoryEvent)))
               .values(created_at=applied))
