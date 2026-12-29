from datetime import UTC, datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Application, Job, JobSkill, ScreeningResult
from app.models.enums import ApplicationStatus, SkillImportance
from app.schemas.jobs import JobIn, JobStats
from app.services import profiles, skills

_ADVANCED = (ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW, ApplicationStatus.SELECTED)
# Changing any of these can change scores.
_CRITERIA = ("title", "description", "responsibilities", "qualifications", "min_years",
             "education_level", "education_fields", "weights")


def apply(db: Session, job: Job, body: JobIn) -> bool:
    """Copy form values onto a job. Returns whether anything that affects scores changed."""
    values = body.model_dump(exclude={"required_skills", "preferred_skills"}, mode="json")
    changed = any(_plain(getattr(job, f)) != _plain(values[f]) for f in _CRITERIA)
    for field, value in values.items():
        setattr(job, field, value)
    changed = set_skills(db, job, body.required_skills, body.preferred_skills) or changed
    if changed:
        job.criteria_changed_at = datetime.now(UTC)
        profiles.sync_requirements(db, job)
    return changed


def _plain(value):
    return float(value) if hasattr(value, "as_tuple") else value


def set_skills(db: Session, job: Job, required: list[str], preferred: list[str]) -> bool:
    before = {(js.skill_id, js.importance) for js in job.skills}
    wanted: dict[int, tuple] = {}
    for names, importance in ((required, SkillImportance.REQUIRED), (preferred, SkillImportance.PREFERRED)):
        for skill in skills.resolve(db, names).values():
            wanted.setdefault(skill.id, (skill, importance))  # required wins over preferred
    after = {(skill_id, importance.value) for skill_id, (_, importance) in wanted.items()}
    if before == after:
        return False
    kept = {js.skill_id: js for js in job.skills if js.skill_id in wanted}
    for skill_id, (_, importance) in wanted.items():
        if skill_id in kept:
            kept[skill_id].importance = importance
    job.skills = [*kept.values(), *(JobSkill(skill=skill, importance=importance)
                                    for skill_id, (skill, importance) in wanted.items() if skill_id not in kept)]
    return True


def stats(db: Session, job_ids: list) -> dict:
    result = {job_id: JobStats() for job_id in job_ids}
    counts = db.execute(select(
        Application.job_id, func.count(),
        func.sum(case((Application.status.in_(_ADVANCED), 1), else_=0)),
    ).where(Application.job_id.in_(job_ids)).group_by(Application.job_id))
    for job_id, total, advanced in counts:
        result[job_id].candidates, result[job_id].shortlisted = total, advanced
    scores = db.execute(select(
        ScreeningResult.job_id, func.count(), func.avg(ScreeningResult.overall_score),
        func.max(ScreeningResult.overall_score),
    ).join(Application, (Application.job_id == ScreeningResult.job_id)
           & (Application.candidate_id == ScreeningResult.candidate_id))
        .where(ScreeningResult.job_id.in_(job_ids)).group_by(ScreeningResult.job_id))
    for job_id, total, average, top in scores:
        entry = result[job_id]
        entry.screened, entry.average_score, entry.top_score = total, round(float(average), 1), float(top)
    return result
