"""Turns stored results into reports."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant import STAGE_LABELS
from app.core.text import counted
from app.models import Application, Candidate, Job, ScreeningHistory, ScreeningResult, User
from app.nlp.matching import SIGNAL_LABELS, SIGNALS
from app.reports.document import Report, Table
from app.services import insights, profiles


def _name(person: Candidate, contacts: bool) -> str:
    """Without contact details, the email address must not stand in for a missing name either."""
    return person.display_name if contacts else person.full_name or "Unnamed candidate"


def _found(match: dict) -> str:
    return f"Shown by {match['proven_by']}" if match.get("proven_by") else "Found in the resume"


def _score(value) -> float | str:
    return "Not assessed" if value is None else round(float(value), 1)


def _weights(weights: dict) -> str:
    total = sum(weights.values()) or 1
    return ", ".join(f"{SIGNAL_LABELS[k]} {100 * weights.get(k, 0) / total:.0f}%" for k in SIGNALS)


def _ranked(db: Session, job: Job) -> list:
    return list(db.execute(
        select(ScreeningResult, Application)
        .outerjoin(Application, (Application.job_id == ScreeningResult.job_id)
                   & (Application.candidate_id == ScreeningResult.candidate_id))
        .where(ScreeningResult.job_id == job.id)
        .order_by(ScreeningResult.overall_score.desc(), ScreeningResult.candidate_id)).unique())


def _years(details: dict) -> float | str:
    experience = next(s for s in details["signals"] if s["key"] == "experience")["details"]
    return experience.get("relevant_years", "")


def _pipeline(ranked: list) -> list:
    """The people in the job's own pipeline, or everyone scored when it has none."""
    return [pair for pair in ranked if pair[1]] or ranked


def ranking(db: Session, job: Job, user: User, pool: bool = False, contacts: bool = False) -> Report:
    ranked = _ranked(db, job)
    rows = [[
        i, _name(r.candidate, contacts), *([r.candidate.email or ""] if contacts else []), _score(r.overall_score),
        *(_score(getattr(r, f"{k}_score")) for k in SIGNALS), _years(r.details),
        ", ".join(m["name"] for m in r.details["matched_skills"]),
        ", ".join(m["name"] for m in r.details["missing_required"]),
        STAGE_LABELS[a.status] if a else "Not in pipeline", "Yes" if r.needs_review else "No",
    ] for i, (r, a) in enumerate(ranked if pool else _pipeline(ranked), 1)]
    email = [("Email", 14)] if contacts else []
    return Report(
        f"Candidate ranking: {job.title}", " | ".join(p for p in (job.department, job.location) if p),
        [("Candidates scored", str(len(rows))), ("Weights", _weights(profiles.weights_for(db, job, user)))],
        tables=[Table("Ranking", ["Rank", "Candidate", *(name for name, _ in email), "Match", "Keywords", "Meaning", "Skills", "Experience",
                                  "Education", "Relevant years", "Matched skills", "Missing required", "Stage",
                                  "Needs review"], rows,
                      [4, 12, *(width for _, width in email), 6, 7, 7, 6, 8, 8, 7, 24, 18, 11, 6], not_printed=("Email",))], landscape=True)


def summary(db: Session, job: Job, user: User) -> Report:
    ranked = _pipeline(_ranked(db, job))
    scores = [float(r.overall_score) for r, _ in ranked]
    stages = Counter(db.scalars(select(Application.status).where(Application.job_id == job.id)))
    missing = Counter(m["name"] for r, _ in ranked for m in r.details["missing_required"])
    matched = Counter(m["name"] for r, _ in ranked for m in r.details["matched_skills"])
    review = [(r, a) for r, a in ranked if r.needs_review]
    paragraphs = []
    if scores:
        complete = sum(not r.details["missing_required"] for r, _ in ranked)
        paragraphs.append(f"{counted(len(scores), 'candidate')} scored. The average match is {sum(scores) / len(scores):.1f} "
                          f"and the highest is {scores[0]:.1f}. {complete} {'shows' if complete == 1 else 'show'} every "
                          f"required skill and {len(review)} {'needs' if len(review) == 1 else 'need'} a manual check.")
    else:
        paragraphs.append("No candidates have been scored for this job yet.")
    bands = [(low, high, sum(low <= s < high for s in scores)) for low, high in
             ((80, 101), (60, 80), (40, 60), (20, 40), (0, 20))]
    skills = sorted({*missing, *matched}, key=lambda s: (-missing[s], s))
    return Report(
        f"Screening summary: {job.title}", " | ".join(p for p in (job.department, job.location) if p),
        [("Status", job.status.capitalize()), ("Minimum experience", f"{float(job.min_years):g} years"),
         ("Required skills", ", ".join(sorted(job.skill_names("required"))) or "None"),
         ("Weights", _weights(profiles.weights_for(db, job, user)))],
        paragraphs,
        [Table("Highest matches", ["Rank", "Candidate", "Match", "Summary", "Stage"],
               [[i, _name(r.candidate, False), _score(r.overall_score), r.details["summary"],
                 STAGE_LABELS[a.status] if a else "Not in pipeline"] for i, (r, a) in enumerate(ranked[:10], 1)],
               [5, 16, 8, 55, 16]),
         Table("Score distribution", ["Match score", "Candidates"],
               [[f"{low} to {min(high, 100)}", n] for low, high, n in bands]),
         Table("Skill coverage", ["Skill", "Candidates with it", "Missing, when required"],
               [[s, matched[s], missing[s]] for s in skills[:25]]),
         Table("Pipeline", ["Stage", "Candidates"], [[label, stages.get(s, 0)] for s, label in STAGE_LABELS.items()]),
         Table("Needs a manual check", ["Candidate", "Reason"],
               [[_name(r.candidate, False), " ".join(m["message"] for m in r.details["review_reasons"])] for r, _ in review],
               [25, 75])])


def candidate(db: Session, person: Candidate, job: Job | None, user: User, contacts: bool = False) -> Report:
    """A candidate evaluation: extracted facts first, calculated results after, each labelled."""
    resume = profiles.active_resume(db, person)
    data = profiles.resume_data(resume) if resume else None
    months = person.total_experience_months
    report = Report(
        f"Candidate report: {_name(person, contacts)}", person.headline or "",
        [*([("Email", person.email or "Not found"), ("Phone", person.phone or "Not found"),
            ("Location", person.location or "Not found")] if contacts else []),
         ("Experience", "Unknown" if months is None else f"{months / 12:.1f} years")])
    if job and resume:
        result, application = insights.result_for(db, job, person.id, user)
        details = result.details
        report.facts += [("Job", job.title), ("Stage", STAGE_LABELS[application.status] if application else "Not in pipeline")]
        report.paragraphs.append(f"Match with {job.title}: {_score(result.overall_score)} of 100. {details['summary']}")
        report.tables.append(Table("Calculated: how the match score was made",
                                   ["Signal", "Score", "Weight", "Points", "Explanation"],
                                   [[s["label"], _score(s["score"]), f"{100 * s['weight']:.0f}%", s["contribution"],
                                     s["explanation"]] for s in details["signals"]], [16, 11, 9, 8, 56]))
        gap = insights.skill_gap(details)
        report.tables.append(Table("Calculated: skills for this job", ["Skill", "Importance", "Result"], [
            *([m["name"], m["importance"].capitalize(), _found(m)] for m in gap["matched"]),
            *([m["name"], m["importance"].capitalize(), "Not found" + (f", related: {', '.join(m['related'])}" if m["related"] else "")]
              for m in gap["recommended"])], [30, 20, 50]))
        if details["review_reasons"]:
            report.tables.append(Table("Please check by hand", ["Reason"], [[m["message"]] for m in details["review_reasons"]]))
    if data:
        report.tables += [
            Table("From the resume: experience", ["Role", "Employer", "Period", "Highlights"],
                  [[e.title or "", e.company or "", " to ".join(p for p in (e.start, "present" if e.is_current else e.end) if p),
                    "\n".join(e.highlights[:4])] for e in data.experience], [20, 18, 14, 48]),
            Table("From the resume: education", ["Qualification", "Institution", "Year"],
                  [[e.degree or "", e.institution or "", e.year or ""] for e in data.education], [45, 40, 15]),
            Table("From the resume: skills", ["Category", "Skills"], _by_category(data.skills), [30, 70])]
        if data.certifications:
            report.tables.append(Table("From the resume: certifications", ["Name", "Issuer", "Year"],
                                       [[c.name, c.issuer or "", c.year or ""] for c in data.certifications]))
    else:
        report.paragraphs.append("This candidate has no readable resume yet.")
    notes = db.scalars(select(ScreeningHistory).where(
        ScreeningHistory.candidate_id == person.id, ScreeningHistory.note.is_not(None))
        .order_by(ScreeningHistory.created_at.desc()).limit(10)).all()
    if notes:
        report.tables.append(Table("Recruiter notes", ["Date", "Note"],
                                   [[n.created_at.strftime("%d %b %Y"), n.note] for n in notes], [18, 82]))
    return report


def _by_category(skills) -> list[list[str]]:
    groups: dict[str, list[str]] = {}
    for skill in skills:
        groups.setdefault(skill.category, []).append(skill.name)
    return [[category, ", ".join(sorted(names))] for category, names in sorted(groups.items())]


def comparison(data: dict) -> Report:
    people, job = data["candidates"], data["job"]
    rows = []
    if job:
        rows += [["Match score", *(p["match"]["overall_score"] for p in people)],
                 *([SIGNAL_LABELS[k], *(_score(p["match"]["scores"][k]) for p in people)] for k in SIGNALS),
                 ["Relevant years", *(p["match"]["relevant_years"] for p in people)],
                 ["Required skills missing", *(", ".join(p["match"]["missing_required"]) or "None" for p in people)]]
    rows += [["Total experience", *("Unknown" if p["experience_years"] is None else f"{p['experience_years']:g} years" for p in people)],
             ["Education", *(p["education_level"].replace("_", " ").capitalize() for p in people)],
             ["Certifications", *(", ".join(p["certifications"]) or "None listed" for p in people)],
             ["Projects", *(", ".join(x["name"] for x in p["projects"]) or "None listed" for p in people)]]
    names = ["Unnamed candidate" if "@" in p["name"] else p["name"] for p in people]
    return Report("Candidate comparison", job["title"] if job else "Without a specific job",
                  [("Candidates", ", ".join(names)), ("Shared skills", ", ".join(data["shared_skills"]) or "None")],
                  tables=[Table("Side by side", ["", *names], rows, [1.2, *([2] * len(names))]),
                          Table("Skills", ["Skill", *names], [
                              [m["skill"] + (" (required)" if m["required"] else ""), *("Yes" if p else "Not found" for p in m["present"])]
                              for m in data["skill_matrix"]])], landscape=len(names) > 3)


def analytics(data: dict, job_title: str | None) -> Report:
    totals, performance = data["totals"], data["performance"]
    days = performance["average_days_to_decision"]
    return Report(
        "Recruitment analytics", f"{data['period']['start']} to {data['period']['end']}" + (f" | {job_title}" if job_title else ""),
        [("Applications", str(totals["applications"])), ("Candidates", str(totals["candidates"])),
         ("Average match", str(totals["average_score"] if totals["average_score"] is not None else "No scores")),
         ("Median match", str(totals["median_score"] if totals["median_score"] is not None else "No scores")),
         ("Advanced past review", "No data" if performance["advance_rate"] is None else f"{performance['advance_rate']}%"),
         ("Days to first decision", "No data" if days is None else str(days))],
        tables=[Table("Jobs", ["Job", "Applications", "Average match", "Advanced", "Selected"],
                      [[j["title"], j["applications"], j["average_score"], j["advanced"], j["selected"]] for j in data["jobs"]]),
                Table("Pipeline", ["Stage", "Candidates"], [[STAGE_LABELS[p["status"]], p["count"]] for p in data["pipeline"]]),
                Table("Match scores", ["Score", "Candidates"], [[s["band"], s["count"]] for s in data["scores"]]),
                Table("Most common skills", ["Skill", "Category", "Candidates"],
                      [[s["skill"], s["category"], s["candidates"]] for s in data["skills"]]),
                Table("Experience", ["Experience", "Candidates"], [[e["band"], e["count"]] for e in data["experience"]]),
                Table("Education", ["Highest level", "Candidates"],
                      [[e["level"].replace("_", " ").capitalize(), e["count"]] for e in data["education"]]),
                Table("Applications over time", ["Date", "Applications"],
                      [[str(a["date"]), a["count"]] for a in data["applications"] if a["count"]])])
