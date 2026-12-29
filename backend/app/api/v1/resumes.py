import hashlib
import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, IP, Member, owned
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.rate_limit import rate_limit
from app.models import Candidate, Job, Resume, ResumeVersion
from app.models.enums import ResumeStatus, RoleName
from app.nlp.extraction import DOCX_MIME, detect_type
from app.nlp.schema import ResumeData
from app.reports.resume_docx import resume_to_docx
from app.schemas.candidates import ResumeOut
from app.schemas.common import Message, Page
from app.services import accounts, audit, platform, processing, storage

router = APIRouter(prefix="/resumes", tags=["Resume Management"])
parsing = APIRouter(prefix="/resumes", tags=["Resume Parsing"])


def to_out(resume: Resume) -> ResumeOut:
    version = resume.current_version
    data = version.data if version else {}
    scores = [c["score"] for c in (data.get("confidence") or {}).values()]
    similar = None
    if resume.similar_to_id:
        from sqlalchemy.orm import object_session

        other = object_session(resume).get(Resume, resume.similar_to_id)
        similar = other.candidate_id if other and other.candidate_id != resume.candidate_id else None
    return ResumeOut(
        id=resume.id, candidate_id=resume.candidate_id,
        candidate_name=resume.candidate.display_name if resume.candidate else None,
        batch_id=resume.batch_id, filename=resume.original_filename, content_type=resume.content_type,
        size_bytes=resume.size_bytes, status=resume.status, error=resume.error, warnings=resume.warnings,
        page_count=resume.page_count, ocr_used=resume.ocr_used, processing_ms=resume.processing_ms,
        target_job_id=resume.target_job_id, similar_candidate_id=similar, missing=data.get("missing", []),
        confidence=round(sum(scores) / len(scores), 2) if scores else None, created_at=resume.created_at)


def _query(user):
    return select(Resume).where(Resume.owner_id == user.id).options(
        selectinload(Resume.versions), selectinload(Resume.candidate))


def _safe_name(name: str | None) -> str:
    name = re.sub(r"[\x00-\x1f<>:\"/\\|?*]+", "_", (name or "resume").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])
    return name.strip(" .")[-200:] or "resume"


@router.post("", status_code=202, dependencies=[Depends(rate_limit("upload", 30, 60))])
def upload(user: Member, db: DB, ip: IP, files: Annotated[list[UploadFile], File()],
           job_id: Annotated[uuid.UUID | None, Form()] = None,
           candidate_id: Annotated[uuid.UUID | None, Form()] = None):
    """Upload PDF, DOCX or TXT resumes. Valid files are queued and processed in the background.

    Each file is accepted or rejected on its own, so one bad file does not stop the rest.
    """
    settings = get_settings()
    if len(files) > settings.max_files_per_upload:
        raise AppError(f"Upload at most {settings.max_files_per_upload} files at a time.")
    if user.role_name == RoleName.CANDIDATE:
        candidate = db.scalar(select(Candidate).where(Candidate.owner_id == user.id, Candidate.is_self))
        candidate_id, job_id = candidate.id, None
    elif candidate_id:
        owned(db, Candidate, candidate_id, user, "Candidate")
    if job_id:
        owned(db, Job, job_id, user, "Job")
    limit_mb = platform.load(db).max_upload_mb
    batch_id, outcomes, queued = uuid.uuid4(), [], []
    seen: dict[str, str] = {}
    for upload_file in files:
        name = _safe_name(upload_file.filename)
        # Reads one byte past the limit, so an oversized file is never held in memory in full.
        data = upload_file.file.read(limit_mb * 1024 * 1024 + 1)
        problem = kind = None
        if not data:
            problem = "The file is empty."
        elif len(data) > limit_mb * 1024 * 1024:
            problem = f"The file is larger than {limit_mb} MB."
        else:
            kind = detect_type(data, name)
            if kind is None:
                known = name.lower().endswith((".pdf", ".docx", ".txt"))
                problem = ("The content of this file is not what its name says. It may be damaged or renamed." if known
                           else "Only PDF, DOCX and TXT files are supported.")
        digest = hashlib.sha256(data).hexdigest()
        if not problem and digest in seen:
            problem = f"Duplicate: the same file as {seen[digest]}."
        if not problem:
            twin = db.scalar(select(Resume).where(
                Resume.owner_id == user.id, Resume.sha256 == digest, Resume.status != ResumeStatus.FAILED).limit(1))
            if twin:
                problem = f"Duplicate: already uploaded as {twin.original_filename}."
        if problem:
            outcomes.append({"filename": name, "accepted": False, "error": problem, "resume_id": None})
            continue
        seen[digest] = name
        resume = Resume(owner_id=user.id, candidate_id=candidate_id, target_job_id=job_id, batch_id=batch_id,
                        original_filename=name, storage_key=storage.save(data), content_type=kind,
                        size_bytes=len(data), sha256=digest)
        db.add(resume)
        db.flush()
        queued.append(resume.id)
        outcomes.append({"filename": name, "accepted": True, "error": None, "resume_id": resume.id})
    if queued:
        audit.record(db, "resume.uploaded", actor_id=user.id, entity_type="job" if job_id else None,
                     entity_id=job_id, ip=ip, count=len(queued))
    db.commit()
    for resume_id in queued:
        processing.submit(resume_id)
    return {"batch_id": batch_id, "accepted": len(queued), "rejected": len(files) - len(queued),
            "files": outcomes}


@router.get("", response_model=Page[ResumeOut])
def list_resumes(user: Member, db: DB, status: ResumeStatus | None = None, job_id: uuid.UUID | None = None,
                 q: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """Resumes, searched and filtered by status or job."""
    query = _query(user)
    if status:
        query = query.where(Resume.status == status)
    if job_id:
        query = query.where(Resume.target_job_id == job_id)
    if q:
        query = query.outerjoin(Resume.candidate).where(
            Resume.original_filename.icontains(q, autoescape=True)
            | Candidate.full_name.icontains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.scalars(query.order_by(Resume.created_at.desc(), Resume.id)
                      .offset((page - 1) * page_size).limit(page_size))
    return Page(items=[to_out(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/limits")
def limits(_: Member, db: DB):
    """What one upload may contain."""
    return {"max_mb": platform.load(db).max_upload_mb, "max_files": get_settings().max_files_per_upload}


@router.get("/batches/{batch_id}", response_model=list[ResumeOut])
def batch(batch_id: uuid.UUID, user: Member, db: DB):
    """Progress of one upload."""
    return [to_out(r) for r in db.scalars(_query(user).where(Resume.batch_id == batch_id)
                                          .order_by(Resume.created_at))]


@router.get("/{resume_id}", response_model=ResumeOut)
def get_resume(resume_id: uuid.UUID, user: Member, db: DB):
    """Status and file details of one resume."""
    return to_out(owned(db, Resume, resume_id, user, "Resume"))


@router.get("/{resume_id}/file")
def download(resume_id: uuid.UUID, user: Member, db: DB, ip: IP,
             disposition: Literal["attachment", "inline"] = "attachment"):
    """The original document."""
    resume = owned(db, Resume, resume_id, user, "Resume")
    try:
        data = storage.load(resume.storage_key)
    except FileNotFoundError as exc:
        raise NotFound("The original file is no longer stored.") from exc
    if disposition == "attachment":
        audit.record(db, "resume.downloaded", actor_id=user.id, entity_type="candidate",
                     entity_id=resume.candidate_id,
                     label=resume.candidate.display_name if resume.candidate else None, ip=ip)
        db.commit()
    from urllib.parse import quote

    return Response(data, media_type=resume.content_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(resume.original_filename)}",
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.delete("/{resume_id}", response_model=Message)
def delete_resume(resume_id: uuid.UUID, user: Member, db: DB, ip: IP):
    """Delete the file, what was read from it and its scores."""
    resume = owned(db, Resume, resume_id, user, "Resume")
    if resume.status == ResumeStatus.PROCESSING:
        raise Conflict("This resume is being processed. Try again in a moment.")
    key = resume.storage_key
    audit.record(db, "resume.deleted", actor_id=user.id, entity_type="candidate",
                 entity_id=resume.candidate_id, ip=ip)
    db.delete(resume)
    db.commit()
    accounts.remove_files([key])
    return Message(message="The resume has been deleted.")


# --- Parsing -----------------------------------------------------------------------------------


def _parsed(db, resume_id: uuid.UUID, user) -> Resume:
    resume = owned(db, Resume, resume_id, user, "Resume")
    if resume.status != ResumeStatus.PARSED:
        raise Conflict("This resume has not been read successfully yet.")
    return resume


@parsing.get("/{resume_id}/data")
def get_data(resume_id: uuid.UUID, user: Member, db: DB):
    """Extracted details with a confidence and reason per field, plus the text they came from."""
    resume = _parsed(db, resume_id, user)
    version = resume.current_version
    return {"resume": to_out(resume), "data": version.data, "version_no": version.version_no,
            "version_kind": version.kind, "raw_text": resume.raw_text}


@parsing.put("/{resume_id}/data")
def correct_data(resume_id: uuid.UUID, body: ResumeData, user: Member, db: DB, ip: IP):
    """Save corrected details as a new version and refresh the scores that use them."""
    resume = _parsed(db, resume_id, user)
    body.confidence = {k: v.model_copy(update={"score": 1.0, "reason": "Confirmed by a person"})
                       for k, v in body.confidence.items()}
    refreshed = processing.apply_correction(db, resume, body, user)
    audit.record(db, "resume.corrected", actor_id=user.id, entity_type="candidate",
                 entity_id=resume.candidate_id, label=resume.candidate.display_name, ip=ip)
    db.commit()
    version = resume.current_version
    return {"data": version.data, "version_no": version.version_no, "version_kind": version.kind,
            "scores_refreshed": refreshed}


@parsing.post("/{resume_id}/reprocess", response_model=ResumeOut, status_code=202)
def reprocess(resume_id: uuid.UUID, user: Member, db: DB):
    """Read the original file again. Useful after a failure; corrections stay in the history."""
    resume = owned(db, Resume, resume_id, user, "Resume")
    if resume.status in (ResumeStatus.QUEUED, ResumeStatus.PROCESSING):
        raise Conflict("This resume is already being processed.")
    resume.status, resume.error = ResumeStatus.QUEUED, None
    db.commit()
    processing.submit(resume.id)
    db.expire_all()
    return to_out(db.get(Resume, resume_id))


@parsing.get("/{resume_id}/versions")
def versions(resume_id: uuid.UUID, user: Member, db: DB):
    """Earlier and corrected versions of the extracted details."""
    resume = owned(db, Resume, resume_id, user, "Resume")
    return [{"id": v.id, "version_no": v.version_no, "kind": v.kind, "created_at": v.created_at}
            for v in reversed(resume.versions)]


@parsing.get("/{resume_id}/versions/{version_id}/docx")
def version_docx(resume_id: uuid.UUID, version_id: uuid.UUID, user: Member, db: DB):
    """Download a version, such as an improved draft, as a Word document."""
    owned(db, Resume, resume_id, user, "Resume")
    version = db.get(ResumeVersion, version_id)
    if version is None or version.resume_id != resume_id:
        raise NotFound("Version not found.")
    return Response(resume_to_docx(ResumeData.model_validate(version.data)), media_type=DOCX_MIME, headers={
        "Content-Disposition": f'attachment; filename="resume-v{version.version_no}.docx"'})


