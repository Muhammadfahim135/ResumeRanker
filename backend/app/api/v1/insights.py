"""Analytics and reports."""

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import DB, IP, Admin, RecruiterUser, owned
from app.api.v1.matching import _compare
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.models import Candidate, Job
from app.reports import builders
from app.reports.document import MEDIA_TYPES, Report
from app.services import analytics as figures
from app.services import audit

analytics = APIRouter(prefix="/analytics", tags=["Analytics"])
reports = APIRouter(prefix="/reports", tags=["Reports"], dependencies=[Depends(rate_limit("report", 40, 60))])
Format = Literal["pdf", "csv", "xlsx"]
Contacts = Annotated[bool, Query(description="Include email, phone and location. Off by default, because reports get passed on.")]


def period(start: date | None = None, end: date | None = None) -> tuple[date, date]:
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=89)
    if start > end:
        raise AppError("The start date must not be after the end date.")
    if (end - start).days > 1100:
        raise AppError("Choose a period of at most three years.")
    return start, end


Period = Annotated[tuple[date, date], Depends(period)]


@analytics.get("/dashboard")
def dashboard(user: RecruiterUser, db: DB):
    """Totals, recent activity and what needs attention."""
    return figures.dashboard(db, user)


@analytics.get("/overview")
def overview(user: RecruiterUser, db: DB, dates: Period, job_id: uuid.UUID | None = None):
    """Figures for a period (the last 90 days by default), optionally for one job."""
    if job_id:
        owned(db, Job, job_id, user, "Job")
    return figures.overview(db, user, *dates, job_id)


@analytics.get("/system")
def system(_: Admin, db: DB):
    """Platform-wide aggregates for administrators."""
    return figures.system_overview(db)


# --- Reports -----------------------------------------------------------------------------------


def _send(db, user, ip, report: Report, kind: Format, name: str, entity_type: str | None = None,
          entity_id=None, label=None, contacts: bool = False) -> Response:
    content = report.render(kind)
    audit.record(db, "report.exported", actor_id=user.id, entity_type=entity_type, entity_id=entity_id, label=label,
                 ip=ip, format=kind, report=name, contacts=contacts)
    db.commit()
    filename = f"{re.sub(r'[^A-Za-z0-9]+', '-', f'{name} {label or ""}').strip('-').lower()}.{kind}"
    return Response(content, media_type=MEDIA_TYPES[kind], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}", "Cache-Control": "private, no-store"})


@reports.get("/jobs/{job_id}/ranking")
def ranking_report(job_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP, format: Format = "pdf", pool: bool = False,
                   contacts: Contacts = False):
    """Scored candidates in the job's pipeline; `pool` adds everyone else scored for the job."""
    job = owned(db, Job, job_id, user, "Job")
    return _send(db, user, ip, builders.ranking(db, job, user, pool, contacts), format, "ranking", "job", job.id, job.title, contacts)


@reports.get("/jobs/{job_id}/summary")
def summary_report(job_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP, format: Format = "pdf"):
    """One screening: criteria, weights, totals and common gaps."""
    job = owned(db, Job, job_id, user, "Job")
    return _send(db, user, ip, builders.summary(db, job, user), format, "screening-summary", "job", job.id, job.title)


@reports.get("/candidates/{candidate_id}")
def candidate_report(candidate_id: uuid.UUID, user: RecruiterUser, db: DB, ip: IP, job_id: uuid.UUID | None = None,
                     format: Format = "pdf", contacts: Contacts = False):
    """One candidate: score, evidence, skills and experience."""
    person = owned(db, Candidate, candidate_id, user, "Candidate")
    job = owned(db, Job, job_id, user, "Job") if job_id else None
    return _send(db, user, ip, builders.candidate(db, person, job, user, contacts), format, "candidate", "candidate",
                 person.id, person.full_name, contacts)


@reports.get("/comparison")
def comparison_report(user: RecruiterUser, db: DB, ip: IP, candidate_ids: list[uuid.UUID] = Query(min_length=2, max_length=5),
                      job_id: uuid.UUID | None = None, format: Format = "pdf"):
    """Two to five candidates side by side."""
    return _send(db, user, ip, builders.comparison(_compare(db, user, candidate_ids, job_id)), format, "comparison")


@reports.get("/analytics")
def analytics_report(user: RecruiterUser, db: DB, ip: IP, dates: Period, job_id: uuid.UUID | None = None,
                     format: Format = "pdf"):
    """The analytics figures for a period."""
    job = owned(db, Job, job_id, user, "Job") if job_id else None
    report = builders.analytics(figures.overview(db, user, *dates, job_id), job.title if job else None)
    return _send(db, user, ip, report, format, "analytics")
