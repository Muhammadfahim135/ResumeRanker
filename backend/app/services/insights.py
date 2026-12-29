"""Read-side analysis built on matching results: skill gaps, comparison, multi-job matching and
semantic search."""

from collections import defaultdict

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.models import Application, Candidate, Job, Resume, ResumeChunk, ScreeningResult, User
from app.models.enums import JobStatus
from app.nlp.embeddings import embedder
from app.nlp.matching import SIGNALS
from app.nlp.skills import proven_by, skill_info
from app.services import profiles, screening


def result_for(db: Session, job: Job, candidate_id, owner: User) -> tuple[ScreeningResult, Application | None]:
    """The stored result for a pair, calculated on first use."""
    query = select(ScreeningResult).where(
        ScreeningResult.job_id == job.id, ScreeningResult.candidate_id == candidate_id)
    result = db.scalar(query)
    if result is None:
        run = screening.screen(db, job, owner, [candidate_id])
        if not run.candidate_count:
            raise Conflict("This candidate has no readable resume to compare with the job.")
        db.commit()
        result = db.scalar(query)
    application = db.scalar(select(Application).where(
        Application.job_id == job.id, Application.candidate_id == candidate_id))
    return result, application


def skill_gap(details: dict) -> dict:
    matched, required, preferred = (details[k] for k in ("matched_skills", "missing_required", "missing_preferred"))
    categories: dict[str, dict] = defaultdict(lambda: {"matched": 0, "missing": 0})
    for skill in matched:
        categories[skill["category"]]["matched"] += 1
    for skill in (*required, *preferred):
        categories[skill["category"]]["missing"] += 1
    counts = {level: sum(m["importance"] == level for m in matched) for level in ("required", "preferred")}
    totals = {"required": counts["required"] + len(required), "preferred": counts["preferred"] + len(preferred)}

    def percent(part: int, whole: int) -> float | None:
        return round(100 * part / whole, 1) if whole else None

    recommended = []
    for importance, group in (("required", required), ("preferred", preferred)):
        # Skills close to something the candidate knows come first: they are quicker to learn.
        for skill in sorted(group, key=lambda s: (not s["related"], s["name"])):
            reason = f"Builds on {', '.join(skill['related'][:2])}." if skill["related"] else None
            recommended.append({**skill, "importance": importance, "reason": reason})
    additional = defaultdict(list)
    for name in details["additional_skills"]:
        additional[skill_info(name)[0]].append(name)
    return {
        "matched": matched, "missing_required": required, "missing_preferred": preferred,
        "additional": [{"category": c, "skills": sorted(names)} for c, names in sorted(additional.items())],
        "coverage": {"overall": percent(len(matched), sum(totals.values())),
                     "required": percent(counts["required"], totals["required"]),
                     "preferred": percent(counts["preferred"], totals["preferred"])},
        "counts": {**{f"{k}_matched": v for k, v in counts.items()}, **{f"{k}_total": v for k, v in totals.items()}},
        "categories": [{"category": c, **v} for c, v in sorted(
            categories.items(), key=lambda item: -(item[1]["matched"] + item[1]["missing"]))],
        "recommended": recommended,
    }


def match_jobs(db: Session, candidate: Candidate, owner: User, status: JobStatus | None) -> dict:
    resume = profiles.active_resume(db, candidate)
    if resume is None:
        raise Conflict("This candidate has no readable resume yet.")
    query = select(Job).where(Job.owner_id == owner.id)
    if status:
        query = query.where(Job.status == status)
    profile = profiles.resume_profile(resume)
    applied = {a.job_id: a.status for a in candidate.applications}
    matches = []
    for job in db.scalars(query):
        match = profiles.job_matcher(db, job, owner).match(profile)
        matches.append({
            "job_id": job.id, "title": job.title, "department": job.department, "status": job.status,
            "overall_score": match.overall, "scores": {k: match.signal(k).score for k in SIGNALS},
            "matched_skills": [m["name"] for m in match.matched_skills],
            "missing_required": [m["name"] for m in match.missing_required],
            "summary": match.summary, "stage": applied.get(job.id),
        })
    matches.sort(key=lambda m: (-m["overall_score"], m["title"]))
    departments = defaultdict(list)
    for item in matches:
        departments[item["department"] or "No department"].append(item)
    return {
        "candidate": {"id": candidate.id, "name": candidate.display_name, "headline": candidate.headline},
        "matches": matches,
        "departments": sorted(
            ({"department": name, "best_score": max(i["overall_score"] for i in items),
              "best_job": items[0]["title"], "jobs": len(items)} for name, items in departments.items()),
            key=lambda d: -d["best_score"]),
    }


def semantic_search(db: Session, owner: User, query: str, limit: int) -> dict:
    vectors = embedder.encode([query])
    if vectors is None:
        return {"available": False, "results": []}
    # The vector index looks at everyone's passages and the owner is checked afterwards. Without this it
    # stops after 40 passages, so a small account next to a large one could find nothing.
    db.execute(text("set local hnsw.iterative_scan = strict_order"))
    db.execute(text("set local hnsw.max_scan_tuples = 200000"))
    distance = ResumeChunk.embedding.cosine_distance(vectors[0])
    rows = db.execute(
        select(ResumeChunk.content, ResumeChunk.section, Candidate, distance.label("distance"))
        .join(Resume, Resume.id == ResumeChunk.resume_id).join(Candidate, Candidate.id == Resume.candidate_id)
        .where(Resume.owner_id == owner.id, Candidate.is_self.is_(False), ResumeChunk.embedding.is_not(None))
        .order_by(distance).limit(limit * 8)).unique()
    grouped: dict = {}
    for content, section, candidate, value in rows:
        similarity = 1 - float(value)
        if similarity < 0.28:
            continue
        entry = grouped.setdefault(candidate.id, {
            "candidate_id": candidate.id, "name": candidate.display_name, "headline": candidate.headline,
            "similarity": round(similarity, 3), "passages": []})
        if len(entry["passages"]) < 3:
            entry["passages"].append({"text": content, "section": section, "similarity": round(similarity, 3)})
    return {"available": True, "results": list(grouped.values())[:limit]}


def _shows(skill: str, column: dict) -> bool:
    """The resume names the skill, or one that cannot be used without it."""
    found = {*column["skills"], *column["soft_skills"]}
    return skill in found or bool(proven_by(skill) & found)


def compare(db: Session, candidates: list[Candidate], job: Job | None, owner: User) -> dict:
    columns = []
    resumes = profiles.active_resumes(db, [c.id for c in candidates])
    for candidate in candidates:
        resume = resumes.get(candidate.id)
        if resume is None:
            raise Conflict(f"{candidate.display_name} has no readable resume to compare.")
        data = profiles.resume_data(resume)
        months = candidate.total_experience_months
        column = {
            "id": candidate.id, "name": candidate.display_name, "headline": candidate.headline,
            "experience_years": None if months is None else round(months / 12, 1),
            "education_level": candidate.education_level,
            "skills": sorted(s.name for s in data.skills if s.kind == "technical"),
            "soft_skills": sorted(s.name for s in data.skills if s.kind == "soft"),
            "experience": [{"title": e.title, "company": e.company, "start": e.start, "end": e.end,
                            "is_current": e.is_current} for e in data.experience],
            "education": [{"degree": e.degree, "field": e.field, "institution": e.institution}
                          for e in data.education],
            "certifications": [c.name for c in data.certifications],
            "projects": [{"name": p.name, "technologies": p.technologies} for p in data.projects],
            "match": None,
        }
        if job:
            result, application = result_for(db, job, candidate.id, owner)
            details = result.details
            experience = next(s for s in details["signals"] if s["key"] == "experience")["details"]
            column["match"] = {
                "overall_score": float(result.overall_score),
                "scores": {k: None if (v := getattr(result, f"{k}_score")) is None else float(v) for k in SIGNALS},
                "matched_skills": [m["name"] for m in details["matched_skills"]],
                "missing_required": [m["name"] for m in details["missing_required"]],
                "missing_preferred": [m["name"] for m in details["missing_preferred"]],
                "relevant_years": experience.get("relevant_years"), "summary": details["summary"],
                "relevant_projects": [p["name"] for p in experience.get("projects", [])],
                "needs_review": result.needs_review, "stage": application.status if application else None,
            }
        columns.append(column)
    shared = set.intersection(*(set(c["skills"]) for c in columns))
    skills = sorted(set().union(*(c["skills"] for c in columns)))
    required = set()
    if job:
        required = {js.skill.name for js in job.skills if js.importance == "required"}
        skills = sorted(set(skills) | {js.skill.name for js in job.skills},
                        key=lambda s: (s not in required, s not in {js.skill.name for js in job.skills}, s.lower()))
    return {
        "job": job and {"id": job.id, "title": job.title, "min_years": float(job.min_years)},
        "candidates": columns, "shared_skills": sorted(shared),
        "skill_matrix": [{"skill": s, "required": s in required,
                          "job_skill": bool(job) and s in {js.skill.name for js in job.skills},
                          "present": [_shows(s, c) for c in columns]} for s in skills],
    }
