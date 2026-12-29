"""Recruitment assistant.

Questions are routed to a small set of database queries scoped to the signed-in recruiter. Answers
are composed from the returned rows, so there is nothing to make up: when no row matches, the
answer says so. An LLM, when configured, may only reword a finished answer.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import guard
from app.ai.provider import BUILT_IN, get_provider, try_llm
from app.core.text import counted
from app.models import Application, Candidate, ExtractedSkill, Job, Resume, ScreeningResult, Skill, User
from app.models.enums import ApplicationStatus, JobStatus, ResumeStatus
from app.nlp.embeddings import embedder
from app.nlp.redact import redact
from app.nlp.skills import match_line
from app.services import insights, profiles

MAX_ROWS = 10
STAGE_LABELS = {
    "new_application": "New Application", "resume_uploaded": "Resume Uploaded", "under_review": "Under Review",
    "shortlisted": "Shortlisted", "interview_scheduled": "Interview Scheduled", "selected": "Selected",
    "rejected": "Rejected", "on_hold": "On Hold",
}


@dataclass
class Answer:
    intent: str
    text: str
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)  # {"cells": [...], "link": "/path" | None}
    suggestions: list[str] = field(default_factory=list)
    job_id: str | None = None
    candidate_ids: list[str] = field(default_factory=list)
    engine: str = BUILT_IN
    notice: str | None = None

    def payload(self) -> dict:
        return {k: getattr(self, k) for k in ("intent", "columns", "rows", "suggestions", "job_id",
                                              "candidate_ids", "engine", "notice")}


@dataclass
class Query:
    db: Session
    user: User
    text: str
    jobs: list[Job]
    job: Job | None
    candidates: list[Candidate]
    skills: list[str]
    limit: int
    job_named: bool  # named in this question, not carried over from the last one


# --- Safety ------------------------------------------------------------------------------------

_PROTECTED = re.compile(
    r"\b(?:gender|sex|male|males|female|females|man|men|woman|women|girls?|boys?|age|aged|old|older|young|younger|"
    r"youngest|oldest|elderly|race|racial|ethnic\w*|black|white people|asian|hispanic|arab|jew\w*|muslim\w*|"
    r"christian\w*|hindu\w*|sikh\w*|religio\w*|nationalit\w+|immigrant\w*|citizenship|foreign\w*|pregnan\w*|"
    r"married|marital|single mothers?|children|kids|disab\w+|handicap\w*|health condition\w*|gay|lesbian|"
    r"straight people|transgender|sexual\w*|political\w*)\b", re.I)
# "How old is this posting", "5 years old codebase" and similar everyday uses.
_PROTECTED_OK = re.compile(r"\bhow old (?:is|are) (?:the|this|these|my) (?:job|posting|opening|resume|data)", re.I)
_DECISION = re.compile(
    r"\b(?:who|which|whom)\b.*\b(?:should|do|would|must)\b.*\b(?:hire|reject|fire|select|pick|choose)\b|"
    r"^(?:please |can you |could you )?(?:hire|reject|shortlist|move|delete|remove|email|contact|invite)\b|"
    r"\bbest (?:person|human)\b|\bpersonality\b|\btrustworthy\b|\bhonest person\b", re.I)


# --- Entity recognition ------------------------------------------------------------------------


def _words(text: str) -> list[str]:
    return re.findall(r"[\w+#.]+", text.lower())


def find_job(text: str, jobs: list[Job]) -> Job | None:
    """The job whose title is mentioned. A unique part of a title is enough ("the marketing job")."""
    lowered = f" {' '.join(_words(text))} "
    whole = [j for j in jobs if f" {' '.join(_words(j.title))} " in lowered]
    if whole:
        return max(whole, key=lambda j: (len(j.title), j.status == JobStatus.OPEN))
    asked, scored = set(_words(text)), []
    generic = {"senior", "junior", "lead", "manager", "the", "and", "of", "a", "job", "role"}
    # "Who knows React?" asks about a skill, "the React job" and "for React" about a job.
    about_job = re.search(r"\b(?:jobs?|roles?|positions?|openings?|vacanc(?:y|ies))\b", lowered)
    asked -= {w for w in asked if not about_job and f" for {w} " not in lowered and f" for the {w} " not in lowered
              and match_line(w, in_skill_section=False)}
    for job in jobs:
        words = set(_words(job.title)) - generic
        overlap = len(words & asked)
        if overlap and overlap >= len(words) / 2:
            scored.append((overlap / len(words), job))
    scored.sort(key=lambda pair: -pair[0])
    if scored and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


# "Newest" is only said of a posting. "Latest" can also be the job a candidate holds, so it needs "my", "our" or "for".
_NEWEST_JOB = re.compile(
    r"\b(?:newest|(?:my|our|for|for the) (?:latest|most recent)) (open )?(?:job|role|position|opening|vacancy)\b", re.I)


def newest_job(text: str, jobs: list[Job]) -> Job | None:
    """The job created last, when the question asks for "my newest job" instead of naming one."""
    asked = _NEWEST_JOB.search(text)
    if not asked:
        return None
    return max((j for j in jobs if not asked[1] or j.status == JobStatus.OPEN), key=lambda j: j.created_at, default=None)


def find_candidates(text: str, people: list[Candidate]) -> list[Candidate]:
    """Candidates named in the text, in order of mention. Single names count when unambiguous."""
    lowered = text.lower()
    parts = Counter(p for c in people for p in set(_words(c.full_name or "")))
    found = []
    for person in people:
        name = (person.full_name or "").lower()
        if not name:
            continue
        position = lowered.find(name)
        if position < 0:
            for part in _words(name):
                hit = re.search(rf"\b{re.escape(part)}\b", lowered) if len(part) > 2 and parts[part] == 1 else None
                if hit and not match_line(text[hit.start():hit.end()], in_skill_section=False):
                    position = hit.start()
                    break
        if position >= 0:
            found.append((position, person))
    return [person for _, person in sorted(found, key=lambda pair: pair[0])]


# --- Intents -----------------------------------------------------------------------------------


def _score(value) -> str:
    return "Not scored" if value is None else f"{float(value):.1f}"


def _link(candidate_id, job_id=None) -> str:
    return f"/candidates/{candidate_id}" + (f"?job={job_id}" if job_id else "")


def _results(q: Query, job: Job) -> list[tuple[ScreeningResult, Application | None]]:
    """Scores of the people in the job's pipeline, or of everyone scored when it has no pipeline."""
    rows = list(q.db.execute(
        select(ScreeningResult, Application)
        .outerjoin(Application, (Application.job_id == ScreeningResult.job_id)
                   & (Application.candidate_id == ScreeningResult.candidate_id))
        .where(ScreeningResult.job_id == job.id).order_by(ScreeningResult.overall_score.desc())).unique())
    return [pair for pair in rows if pair[1]] or rows


def _need_job(q: Query, intent: str) -> Answer | None:
    """An answer asking which job is meant, or None when it is known."""
    if q.job:
        return None
    if not q.jobs:
        return Answer(intent, "You have no jobs yet. Create a job and upload resumes to it, then ask again.")
    return Answer(intent, "Which job do you mean?", ["Job", "Status"],
                  [{"cells": [j.title, j.status], "link": f"/jobs/{j.id}"} for j in q.jobs[:MAX_ROWS]],
                  [f"{q.text.rstrip('?. ')} for {j.title}?" for j in q.jobs[:3]])


def _not_screened(q: Query, intent: str) -> Answer:
    return Answer(intent, f"No candidates have been screened for {q.job.title} yet. Open the job and run a "
                  "screening first.", job_id=str(q.job.id))


def top_candidates(q: Query) -> Answer:
    if ask := _need_job(q, "top_candidates"):
        return ask
    results = _results(q, q.job)
    if not results:
        return _not_screened(q, "top_candidates")
    shown = results[:q.limit]
    best = shown[0][0]
    text = (f"{best.candidate.display_name} has the highest match score for {q.job.title} at "
            f"{_score(best.overall_score)}. ")
    text += (f"Here are the top {len(shown)} of {len(results)} screened candidates." if len(shown) > 1
             else "No one else has been screened for it.")
    text += " Scores measure how closely a resume matches this job, not how good a person is."
    return Answer(
        "top_candidates", text, ["Candidate", "Match", "Required skills missing", "Stage"],
        [{"cells": [r.candidate.display_name, _score(r.overall_score),
                    ", ".join(m["name"] for m in r.details["missing_required"][:4]) or "None",
                    STAGE_LABELS.get(a.status) if a else "Not in pipeline"], "link": _link(r.candidate_id, q.job.id)}
         for r, a in shown],
        [f"Why did {best.candidate.display_name} get this score?", f"Who meets all required skills for {q.job.title}?",
         f"Summarise the screening for {q.job.title}"],
        str(q.job.id), [str(r.candidate_id) for r, _ in shown])


def skill_search(q: Query) -> Answer:
    if not q.skills:
        if term := _asked_term(q.text):
            return _text_search(q, term)
        return Answer("skill_search", "Which skill should I look for? For example: \"Who knows Python and Docker?\"")
    latest = (select(Resume.id).where(Resume.owner_id == q.user.id, Resume.status == ResumeStatus.PARSED)
              .distinct(Resume.candidate_id).order_by(Resume.candidate_id, Resume.created_at.desc()))
    either = bool(re.search(r"\bor\b", q.text, re.I))
    query = (select(Candidate, func.array_agg(Skill.name)).join(Resume, Resume.candidate_id == Candidate.id)
             .join(ExtractedSkill, ExtractedSkill.resume_id == Resume.id)
             .join(Skill, Skill.id == ExtractedSkill.skill_id)
             .where(Candidate.owner_id == q.user.id, Candidate.is_self.is_(False), Resume.id.in_(latest),
                    Skill.name.in_(q.skills)).group_by(Candidate.id))
    if q.job and q.job_named:
        query = query.where(Candidate.id.in_(select(Application.candidate_id).where(Application.job_id == q.job.id)))
    people = [(c, names) for c, names in q.db.execute(query) if either or len(set(names)) == len(q.skills)]
    people.sort(key=lambda pair: (-len(set(pair[1])), -(pair[0].total_experience_months or 0)))
    wanted = (" or " if either else " and ").join(q.skills)
    scope = f" among candidates for {q.job.title}" if q.job and q.job_named else ""
    if not people:
        text = f"No resume mentions {wanted}{scope}."
        return Answer("skill_search", text, suggestions=[f"Who knows {s}?" for s in q.skills[:3]] if len(q.skills) > 1 else [])
    text = (f"{len(people)} candidate{'s mention' if len(people) != 1 else ' mentions'} {wanted} in their "
            f"resume{'s' if len(people) != 1 else ''}{scope}.")
    if len(people) > MAX_ROWS:
        text += f" The first {MAX_ROWS} are shown, most experience first."
    return Answer(
        "skill_search", text, ["Candidate", "Current role", "Skills found", "Experience"],
        [{"cells": [c.display_name, c.headline or "Not stated", ", ".join(sorted(set(names))), _years(c)],
          "link": _link(c.id)} for c, names in people[:MAX_ROWS]],
        [f"Compare {people[0][0].display_name} and {people[1][0].display_name}"] if len(people) > 1 else [],
        candidate_ids=[str(c.id) for c, _ in people[:MAX_ROWS]])


_ASKED = re.compile(r"\b(?:knows?|uses?|used|mentions?|(?:experience|experienced|skilled|familiar|worked) (?:with|in|of))\s+"
                    r"([\w+#./ -]{2,40}?)\s*[?.!]*$", re.I)


def _asked_term(text: str) -> str | None:
    """A skill or tool that is not in the catalogue: "Who knows COBOL?" """
    match = _ASKED.search(text)
    return match[1].strip() if match and len(match[1].split()) <= 3 else None


def _text_search(q: Query, term: str) -> Answer:
    """Look for the words themselves in the resume text, then for a similar meaning."""
    pattern = rf"(^|[^[:alnum:]_]){re.escape(term)}($|[^[:alnum:]_])"
    people = list(q.db.scalars(
        select(Candidate).where(Candidate.owner_id == q.user.id, Candidate.is_self.is_(False), Candidate.id.in_(
            select(Resume.candidate_id).where(Resume.owner_id == q.user.id, Resume.status == ResumeStatus.PARSED,
                                              Resume.raw_text.regexp_match(pattern, "i"))))
        .order_by(Candidate.total_experience_months.desc().nulls_last()).limit(MAX_ROWS)))
    if people:
        return Answer("skill_search", f"{len(people)} candidate{'s mention' if len(people) != 1 else ' mentions'} "
                      f"\"{term}\" in their resume{'s' if len(people) != 1 else ''}.", ["Candidate", "Current role", "Experience"],
                      [{"cells": [c.display_name, c.headline or "Not stated", _years(c)], "link": _link(c.id)} for c in people],
                      candidate_ids=[str(c.id) for c in people])
    if len(term.split()) > 1:
        similar = semantic_search(q)
        if similar.intent == "semantic_search":
            return similar
    return Answer("skill_search", f"No resume mentions {term}.")


def _years(candidate: Candidate) -> str:
    months = candidate.total_experience_months
    return "Unknown" if months is None else f"{months / 12:.1f} years"


def meets_required(q: Query) -> Answer:
    if ask := _need_job(q, "meets_required"):
        return ask
    results = _results(q, q.job)
    if not results:
        return _not_screened(q, "meets_required")
    required = sorted(js.skill.name for js in q.job.skills if js.importance == "required")
    if not required:
        return Answer("meets_required", f"{q.job.title} has no required skills, so there is nothing to check.",
                      job_id=str(q.job.id))
    full = [(r, a) for r, a in results if not r.details["missing_required"]]
    if full:
        text = (f"{len(full)} of {len(results)} screened candidates show{'s' if len(full) == 1 else ''} all "
                f"{len(required)} required skills for {q.job.title}: {', '.join(required)}.")
        shown = full
    else:
        shown = sorted(results, key=lambda pair: len(pair[0].details["missing_required"]))[:5]
        text = f"No screened candidate shows all {len(required)} required skills for {q.job.title}. These are the closest."
    return Answer(
        "meets_required", text, ["Candidate", "Required skills found", "Missing", "Match"],
        [{"cells": [r.candidate.display_name, f"{len(required) - len(r.details['missing_required'])} of {len(required)}",
                    ", ".join(m["name"] for m in r.details["missing_required"]) or "None", _score(r.overall_score)],
          "link": _link(r.candidate_id, q.job.id)} for r, _ in shown[:MAX_ROWS]],
        [f"What skills are candidates missing for {q.job.title}?"], str(q.job.id),
        [str(r.candidate_id) for r, _ in shown[:MAX_ROWS]])


def missing_skills(q: Query) -> Answer:
    if ask := _need_job(q, "missing_skills"):
        return ask
    if q.candidates:
        person = q.candidates[0]
        result = _result(q, person)
        if result is None:
            return Answer("missing_skills", f"{person.display_name} has no readable resume to check.")
        gap = result.details
        required, preferred = gap["missing_required"], gap["missing_preferred"]
        if not required and not preferred:
            text = f"{person.display_name}'s resume shows every skill listed for {q.job.title}."
        else:
            absent = " and ".join(counted(len(group), f"{level} skill")
                                  for level, group in (("required", required), ("preferred", preferred)) if group)
            text = f"For {q.job.title}, {person.display_name}'s resume does not mention {absent}."
            if not required:
                text += " Every required skill was found."
            text += " The person may still have them, so it is worth asking."
        return Answer(
            "missing_skills", text, ["Skill", "Importance", "Related skills they have"],
            [{"cells": [m["name"], level, ", ".join(m["related"]) or "None found"],
              "link": f"/skill-gap?candidate={person.id}&job={q.job.id}"}
             for level, group in (("Required", required), ("Preferred", preferred)) for m in group][:MAX_ROWS],
            [f"Tell me about {person.display_name}"], str(q.job.id), [str(person.id)])
    results = _results(q, q.job)
    if not results:
        return _not_screened(q, "missing_skills")
    counts = Counter(m["name"] for r, _ in results for m in r.details["missing_required"])
    if not counts:
        return Answer("missing_skills", f"No required skill is missing across the {len(results)} screened candidates "
                      f"for {q.job.title}.", job_id=str(q.job.id))
    skill, n = counts.most_common(1)[0]
    return Answer(
        "missing_skills", f"{skill} is the required skill most often missing for {q.job.title}: {n} of {len(results)} "
        f"screened candidates {'does' if n == 1 else 'do'} not mention it.", ["Required skill", "Candidates without it"],
        [{"cells": [name, f"{count} of {len(results)}"], "link": None} for name, count in counts.most_common(MAX_ROWS)],
        [f"Who meets all required skills for {q.job.title}?", f"Who knows {skill}?"], str(q.job.id))


def _result(q: Query, person: Candidate) -> ScreeningResult | None:
    from app.core.errors import Conflict

    try:
        return insights.result_for(q.db, q.job, person.id, q.user)[0]
    except Conflict:
        return None


def compare(q: Query) -> Answer:
    people = q.candidates[:4]
    if len(people) < 2:
        return Answer("compare", "Name two or more candidates to compare, for example: \"Compare "
                      + " and ".join(_example_names(q)) + "\".")
    ready = profiles.active_resumes(q.db, [p.id for p in people])
    without = [p.display_name for p in people if p.id not in ready]
    if without:
        return Answer("compare", f"{', '.join(without)} has no readable resume, so a comparison is not possible yet.")
    data = insights.compare(q.db, people, q.job, q.user)
    rows = [("Experience", ["Unknown" if c["experience_years"] is None else f"{c['experience_years']:g} years"
                            for c in data["candidates"]]),
            ("Education", [c["education_level"].replace("_", " ").capitalize() for c in data["candidates"]]),
            ("Technical skills", [str(len(c["skills"])) for c in data["candidates"]])]
    if q.job:
        matches = [c["match"] for c in data["candidates"]]
        rows = [("Match score", [_score(m["overall_score"]) for m in matches]),
                ("Relevant experience", [f"{m['relevant_years'] or 0:g} years" for m in matches]),
                ("Required skills missing", [", ".join(m["missing_required"][:4]) or "None" for m in matches]), *rows]
    text = f"Here is how {_and([p.display_name for p in people])} compare"
    text += f" for {q.job.title}." if q.job else "."
    if data["shared_skills"]:
        text += f" They share {len(data['shared_skills'])} skills, including {', '.join(data['shared_skills'][:4])}."
    ids = ",".join(str(p.id) for p in people)
    link = f"/compare?candidates={ids}" + (f"&job={q.job.id}" if q.job else "")
    return Answer("compare", text, ["", *(p.display_name for p in people)],
                  [{"cells": [label, *cells], "link": link} for label, cells in rows],
                  [], str(q.job.id) if q.job else None, [str(p.id) for p in people])


def _example_names(q: Query) -> list[str]:
    names = list(q.db.scalars(select(Candidate.full_name).where(
        Candidate.owner_id == q.user.id, Candidate.full_name.is_not(None), Candidate.is_self.is_(False)).limit(2)))
    return names if len(names) == 2 else ["one candidate", "another candidate"]


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def summarise(q: Query) -> Answer:
    if ask := _need_job(q, "summarise"):
        return ask
    results = _results(q, q.job)
    if not results:
        return _not_screened(q, "summarise")
    scores = [float(r.overall_score) for r, _ in results]
    review = sum(r.needs_review for r, _ in results)
    complete = sum(not r.details["missing_required"] for r, _ in results)
    stages = Counter(a.status for _, a in results if a)
    top = results[0][0]
    text = (f"{len(results)} candidates were screened for {q.job.title}. The average match is "
            f"{sum(scores) / len(scores):.1f} and the highest is {scores[0]:.1f} ({top.candidate.display_name}). "
            f"{complete} {'shows' if complete == 1 else 'show'} every required skill, and "
            f"{review} {'needs' if review == 1 else 'need'} a manual check.")
    rows = [("Screened", len(results)), ("Average match", f"{sum(scores) / len(scores):.1f}"),
            ("60 or higher", sum(s >= 60 for s in scores)), ("Show all required skills", complete),
            ("Need a manual check", review),
            *((STAGE_LABELS[s], stages[s]) for s in STAGE_LABELS if stages.get(s))]
    return Answer("summarise", text, ["Measure", "Value"],
                  [{"cells": [k, str(v)], "link": f"/jobs/{q.job.id}/ranking"} for k, v in rows],
                  [f"Show the top candidates for {q.job.title}", f"Which candidates for {q.job.title} need a manual check?"],
                  str(q.job.id))


def needs_review(q: Query) -> Answer:
    jobs = [q.job] if q.job else q.jobs
    found = {}
    for job in jobs:
        for result, _ in _results(q, job):
            if result.needs_review and result.candidate_id not in found:
                found[result.candidate_id] = (result, job)
    failed = list(q.db.scalars(select(Resume).where(
        Resume.owner_id == q.user.id, Resume.status == ResumeStatus.FAILED).limit(5))) if not q.job else []
    where = f" for {q.job.title}" if q.job else ""
    if not found and not failed:
        return Answer("needs_review", f"No resumes{where} are flagged for a manual check.")
    text = f"{len(found)} candidate{'s' if len(found) != 1 else ''}{where} should be checked by a person."
    if failed:
        text += f" {len(failed)} file{'s' if len(failed) != 1 else ''} could not be read."
    rows = [{"cells": [r.candidate.display_name, job.title, " ".join(m["message"] for m in r.details["review_reasons"][:2])],
             "link": _link(r.candidate_id, job.id)} for r, job in list(found.values())[:MAX_ROWS]]
    rows += [{"cells": [f.original_filename, "File", f.error or "Could not be read."], "link": "/resumes"} for f in failed]
    return Answer("needs_review", text, ["Candidate", "Job", "Reason"], rows,
                  job_id=str(q.job.id) if q.job else None, candidate_ids=[str(i) for i in list(found)[:MAX_ROWS]])


def explain_score(q: Query) -> Answer:
    if not q.candidates:
        return Answer("explain_score", "Whose score should I explain? Name the candidate, and the job if there are several.")
    person = q.candidates[0]
    if q.job is None or not q.job_named:
        applied = [a.job for a in person.applications if a.job in q.jobs]
        if applied and q.job not in applied:
            q.job = applied[0]
    if ask := _need_job(q, "explain_score"):
        return ask
    if len(q.candidates) > 1:
        return _explain_difference(q)
    result = _result(q, person)
    if result is None:
        return Answer("explain_score", f"{person.display_name} has no readable resume, so there is no score to explain.")
    signals = result.details["signals"]
    text = (f"{person.display_name} scores {_score(result.overall_score)} for {q.job.title}. "
            f"{result.details['summary']} The table shows how many points each signal added.")
    return Answer(
        "explain_score", text, ["Signal", "Score", "Weight", "Points", "Reason"],
        [{"cells": [s["label"], "Not assessed" if s["score"] is None else f"{s['score']:.1f}",
                    f"{100 * s['weight']:.0f}%", f"{s['contribution']:.1f}", s["explanation"]],
          "link": _link(person.id, q.job.id)} for s in signals],
        [f"What is {person.display_name} missing for {q.job.title}?"], str(q.job.id), [str(person.id)])


def _explain_difference(q: Query) -> Answer:
    """Why two candidates score differently for the same job, one row for each signal."""
    people = q.candidates[:2]
    results = [_result(q, p) for p in people]
    if without := [p.display_name for p, r in zip(people, results, strict=True) if r is None]:
        return Answer("explain_score", f"{_and(without)} has no readable resume, so there is no score to explain.")
    names = [p.display_name for p in people]
    pairs = list(zip(*(r.details["signals"] for r in results), strict=True))
    gap = max(pairs, key=lambda pair: abs(pair[0]["contribution"] - pair[1]["contribution"]))
    text = (f"{names[0]} scores {_score(results[0].overall_score)} and {names[1]} scores "
            f"{_score(results[1].overall_score)} for {q.job.title}. ")
    if gap[0]["contribution"] != gap[1]["contribution"]:
        text += (f"The largest difference is in {gap[0]['label'].lower()}: {gap[0]['contribution']:.1f} points against "
                 f"{gap[1]['contribution']:.1f}. ")
    for name, result in zip(names, results, strict=True):
        if missing := result.details["missing_required"]:
            text += f"Not found for {name}: {', '.join(m['name'] for m in missing[:4])}. "
    return Answer(
        "explain_score", text.strip(), ["Points added", *names, "Difference"],
        [{"cells": [a["label"], *("Not assessed" if s["score"] is None else f"{s['contribution']:.1f}" for s in (a, b)),
                    f"{a['contribution'] - b['contribution']:+.1f}"],
          "link": f"/compare?candidates={','.join(str(p.id) for p in people)}&job={q.job.id}"} for a, b in pairs],
        [f"What is {names[0]} missing for {q.job.title}?"], str(q.job.id), [str(p.id) for p in people])


def candidate_info(q: Query) -> Answer:
    if not q.candidates:
        return Answer("candidate_info", "I could not find that candidate in your records. Check the spelling, or search "
                      "on the Candidates page.")
    person = q.candidates[0]
    resume = profiles.active_resume(q.db, person)
    if resume is None:
        return Answer("candidate_info", f"{person.display_name} is in your records but has no readable resume yet.",
                      candidate_ids=[str(person.id)])
    data = profiles.resume_data(resume)
    current = next((e for e in data.experience if e.title or e.company), None)
    skills = [s.name for s in sorted(data.skills, key=lambda s: -s.confidence) if s.kind == "technical"][:8]
    text = f"{person.display_name}"
    text += f", {person.headline}," if person.headline else ""
    text += f" has {_years(person)} of dated experience" if person.total_experience_months else " lists no dated experience"
    if current:
        text += f". Latest role: {' at '.join(p for p in (current.title, current.company) if p)}"
    text += "."
    rows = [("Skills", ", ".join(skills) or "None recognised"),
            ("Education", "; ".join(" at ".join(p for p in (e.degree, e.institution) if p) for e in data.education[:2]) or "Not found"),
            ("Projects", ", ".join(p.name for p in data.projects[:3]) or "None listed")]
    rows += [(label, value) for label, value in (("Email", person.email), ("Phone", person.phone)) if value]
    rows += [(a.job.title, STAGE_LABELS[a.status]) for a in person.applications[:4]]
    return Answer("candidate_info", text, ["Detail", "From the resume and pipeline"],
                  [{"cells": list(r), "link": _link(person.id)} for r in rows],
                  [f"Why did {person.display_name} get this score?"] if person.applications else [],
                  candidate_ids=[str(person.id)])


_STAGE_WORDS = [
    (re.compile(r"\bshort-?list", re.I), ApplicationStatus.SHORTLISTED),
    (re.compile(r"\binterview", re.I), ApplicationStatus.INTERVIEW),
    (re.compile(r"\bselected|\bhired|\boffer", re.I), ApplicationStatus.SELECTED),
    (re.compile(r"\breject|\bturned down", re.I), ApplicationStatus.REJECTED),
    (re.compile(r"\bon hold", re.I), ApplicationStatus.ON_HOLD),
    (re.compile(r"\bunder review|\bin review", re.I), ApplicationStatus.UNDER_REVIEW),
    (re.compile(r"\bnew appli", re.I), ApplicationStatus.NEW),
]


def by_stage(q: Query) -> Answer:
    stage = next((s for pattern, s in _STAGE_WORDS if pattern.search(q.text)), None)
    query = select(Application).join(Job, Job.id == Application.job_id).where(Job.owner_id == q.user.id)
    if q.job and q.job_named:
        query = query.where(Application.job_id == q.job.id)
    where = f" for {q.job.title}" if q.job and q.job_named else ""
    if stage is None:
        counts = Counter(a.status for a in q.db.scalars(query).unique())
        if not counts:
            return Answer("by_stage", f"There are no candidates in the pipeline{where} yet.")
        return Answer("by_stage", f"{sum(counts.values())} applications are in the pipeline{where}.", ["Stage", "Candidates"],
                      [{"cells": [label, str(counts[s])], "link": None} for s, label in STAGE_LABELS.items() if counts.get(s)])
    rows = list(q.db.scalars(query.where(Application.status == stage)
                             .order_by(Application.status_changed_at.desc())).unique())
    label = STAGE_LABELS[stage]
    if not rows:
        return Answer("by_stage", f"No candidates{where} are at the {label} stage.")
    text = f"{len(rows)} candidate{'s are' if len(rows) != 1 else ' is'} at the {label} stage{where}."
    return Answer("by_stage", text, ["Candidate", "Job", "Since"],
                  [{"cells": [a.candidate.display_name, a.job.title, a.status_changed_at.strftime("%d %b %Y")],
                    "link": _link(a.candidate_id, a.job_id)} for a in rows[:MAX_ROWS]],
                  candidate_ids=[str(a.candidate_id) for a in rows[:MAX_ROWS]])


def by_experience(q: Query) -> Answer:
    number = re.search(r"(\d{1,2})\s*\+?\s*(?:or more )?year", q.text, re.I)
    years = int(number[1]) if number else 0
    below = bool(re.search(r"\b(?:less|fewer|under|below|at most|up to)\b", q.text, re.I))
    months = Candidate.total_experience_months
    query = select(Candidate).where(Candidate.owner_id == q.user.id, Candidate.is_self.is_(False),
                                    months < years * 12 if below else months >= years * 12)
    if q.job and q.job_named:
        query = query.where(Candidate.id.in_(select(Application.candidate_id).where(Application.job_id == q.job.id)))
    people = list(q.db.scalars(query.order_by(months.desc())))
    limit = f"under {years}" if below else f"at least {years}"
    if not people:
        return Answer("by_experience", f"No candidates have {limit} years of dated experience.")
    return Answer(
        "by_experience", f"{len(people)} candidate{'s have' if len(people) != 1 else ' has'} {limit} years of dated experience. "
        "Resumes without dates are not counted.", ["Candidate", "Current role", "Experience"],
        [{"cells": [c.display_name, c.headline or "Not stated", _years(c)], "link": _link(c.id)} for c in people[:MAX_ROWS]],
        candidate_ids=[str(c.id) for c in people[:MAX_ROWS]])


def counts(q: Query) -> Answer:
    db, uid = q.db, q.user.id
    people = db.scalar(select(func.count()).select_from(Candidate).where(Candidate.owner_id == uid, Candidate.is_self.is_(False)))
    resumes = db.scalar(select(func.count()).select_from(Resume).where(Resume.owner_id == uid, Resume.status == ResumeStatus.PARSED))
    open_jobs = sum(j.status == JobStatus.OPEN for j in q.jobs)
    rows = [("Candidates", people), ("Resumes processed", resumes), ("Open jobs", open_jobs), ("All jobs", len(q.jobs))]
    text = f"You have {people} candidates, {resumes} processed resumes and {open_jobs} open jobs."
    if q.job and q.job_named:
        n = db.scalar(select(func.count()).select_from(Application).where(Application.job_id == q.job.id))
        text, rows = f"{q.job.title} has {n} candidates in its pipeline.", [(q.job.title, n), *rows]
    return Answer("counts", text, ["Record", "Count"], [{"cells": [k, str(v)], "link": None} for k, v in rows],
                  job_id=str(q.job.id) if q.job and q.job_named else None)


def semantic_search(q: Query) -> Answer:
    subject = re.sub(r"^\s*(?:please\s+)?(?:can you\s+)?(?:find|show|list|search for|give me|who|which|is there|are there)\b"
                     r"(?:\s+(?:me|us|all|any|candidates?|people|someone|anyone|has|have|with|who|that))*", "", q.text, flags=re.I)
    found = insights.semantic_search(q.db, q.user, subject.strip(" ?.") or q.text, 6)
    if not found["results"]:
        return unknown(q)
    return Answer(
        "semantic_search", "These resumes describe something similar to your question. The closest passage is shown so "
        "you can judge the fit.", ["Candidate", "Closest passage", "Similarity"],
        [{"cells": [r["name"], r["passages"][0]["text"][:220], f"{r['similarity']:.2f}"], "link": _link(r["candidate_id"])}
         for r in found["results"]], candidate_ids=[str(r["candidate_id"]) for r in found["results"]])


def unknown(q: Query) -> Answer:
    title = q.jobs[0].title if q.jobs else "a job"
    return Answer("help", "I can answer questions about your own jobs, candidates and screening results. I did not find a "
                  "match for that one. Here are some things to ask.", suggestions=[
                      f"Show the top candidates for {title}", "Who knows Python?",
                      f"Who meets all required skills for {title}?", "Which resumes need a manual check?"])


HANDLERS: dict[str, Callable[[Query], Answer]] = {
    "top_candidates": top_candidates, "skill_search": skill_search, "meets_required": meets_required,
    "missing_skills": missing_skills, "compare": compare, "summarise": summarise, "needs_review": needs_review,
    "explain_score": explain_score, "candidate_info": candidate_info, "by_stage": by_stage,
    "by_experience": by_experience, "counts": counts,
}

# Checked in order; the first match wins.
_RULES = [
    ("compare", r"\b(?:compare|versus|vs\.?|difference between|side by side)\b"),
    ("needs_review", r"\b(?:manual(?:ly)?|human) (?:review|check\w*)|\bneeds? (?:a )?(?:manual )?(?:review|check\w*)|\bflagged\b|\bcould ?n.t be read\b"),
    ("explain_score", r"\b(?:why|explain|how (?:was|is|did))\b.*\b(?:scor\w*|rank\w*|match\w*)\b"),
    ("meets_required", r"\b(?:meet|meets|satisf\w+|ha(?:s|ve)|with|cover\w*)\b.*\b(?:all|every|required|mandatory)\b.*\b(?:skills?|requirements?)\b"),
    ("missing_skills", r"\bmissing\b|\blacks?\b|\bskills? gaps?\b|\bgaps? in\b"),
    ("summarise", r"\b(?:summar\w+|overview|recap)\b"),
    ("top_candidates", r"\b(?:top|best|highest|strongest|leading)\b|\brank(?:ing|ed)?\b"),
    ("counts", r"\bhow many (?:candidates|resumes|jobs|people|applicants|applications)\b(?!.*\b(?:know|with|short|reject|interview|hold|select)\w*)"),
    ("by_stage", r"\bshort-?list\w*|\binterview\w*|\breject\w*|\bon hold\b|\bunder review\b|\bselected\b|\bpipeline\b|\bstages?\b"),
    ("by_experience", r"\b\d{1,2}\s*\+?\s*(?:or more )?years?\b"),
]
_EXAMPLES = {
    "top_candidates": ["Who fits this job most closely?", "Show me the ranking for this role"],
    "skill_search": ["Who has experience with this technology?", "Find people who can use this tool"],
    "meets_required": ["Who ticks all the boxes for the role?", "Who fulfils the requirements?"],
    "missing_skills": ["What does this candidate still need to learn?", "What is not covered by applicants?"],
    "summarise": ["How did the screening go?", "Give me the state of this job"],
    "needs_review": ["Which resumes had problems?", "What should a person look at again?"],
    "candidate_info": ["Tell me about this candidate", "What is this person's background?"],
    "by_stage": ["Where are candidates in the process?", "Who is waiting for a decision?"],
    "counts": ["What is the total number of applicants?", "Number of open positions"],
}


@lru_cache
def _example_vectors() -> tuple[list[str], np.ndarray] | None:
    pairs = [(intent, text) for intent, texts in _EXAMPLES.items() for text in texts]
    vectors = embedder.encode([text for _, text in pairs])
    return None if vectors is None else ([intent for intent, _ in pairs], vectors)


def route(q: Query) -> str | None:
    text = q.text
    for intent, pattern in _RULES:
        if re.search(pattern, text, re.I):
            if intent == "top_candidates" and q.candidates and not q.job_named:
                return "explain_score"
            if intent == "counts" and q.skills:
                return "skill_search"
            return intent
    if q.skills:
        return "skill_search"
    if q.candidates:
        return "candidate_info"
    if _asked_term(text):
        return "skill_search"
    examples, vector = _example_vectors(), embedder.encode([text])
    if examples and vector is not None:
        scores = examples[1] @ vector[0]
        if scores.max() >= 0.62:
            return examples[0][int(scores.argmax())]
    return None


# --- Entry point -------------------------------------------------------------------------------


class _Reworded(BaseModel):
    answer: str


def answer(db: Session, user: User, text: str, context: dict | None = None) -> Answer:
    """Answer one question. `context` is the previous answer's payload, for follow-up questions."""
    text = re.sub(r"\s+", " ", text).strip()
    people = list(db.scalars(select(Candidate).where(
        Candidate.owner_id == user.id, Candidate.is_self.is_(False)).order_by(Candidate.created_at.desc())))
    mentioned = find_candidates(text, people)
    without_names = text  # surnames such as Young are not questions about age
    for person in mentioned:
        for part in _words(person.full_name or ""):
            without_names = re.sub(rf"\b{re.escape(part)}\b", " ", without_names, flags=re.I)
    if _PROTECTED.search(without_names) and not _PROTECTED_OK.search(text):
        return Answer("declined", "I can't filter, sort or describe candidates by protected or personal characteristics. "
                      "ResumeRanker does not record or infer them. You can ask about skills, experience, education or "
                      "how well a resume matches a job.")
    if _DECISION.search(text):
        return Answer("declined", "That decision is yours to make. I can't choose, contact or move candidates, or judge "
                      "their character. I can show match scores with reasons, skill gaps or a comparison to help you decide.",
                      suggestions=["Which resumes need a manual check?"])
    context = context or {}
    jobs = list(db.scalars(select(Job).where(Job.owner_id == user.id)
                           .order_by((Job.status == JobStatus.OPEN).desc(), Job.created_at.desc())))
    named = find_job(text, jobs) or newest_job(text, jobs)
    job = named or next((j for j in jobs if str(j.id) == context.get("job_id")), None)
    if job is None and sum(j.status == JobStatus.OPEN for j in jobs) == 1:
        job = jobs[0]
    if not mentioned and re.search(r"\b(?:they|them|their|this candidate|that candidate|these|those|he|she|him|her|his)\b", text, re.I):
        wanted = context.get("candidate_ids") or []
        mentioned = [p for i in wanted for p in people if str(p.id) == i]
    outside_title = text
    if named:  # "Python developer" in a job title is not a question about Python
        outside_title = re.sub(re.escape(named.title), " ", text, flags=re.I)
    skills = list(dict.fromkeys(name for name, _ in match_line(outside_title, in_skill_section=False)))
    count = re.search(r"\b(?:top|best|first)\s+(\d{1,2})\b", text, re.I)
    q = Query(db, user, text, jobs, job, mentioned, skills, min(int(count[1]), 25) if count and int(count[1]) else 5,
              named is not None)
    intent = route(q)
    result = HANDLERS[intent](q) if intent else semantic_search(q)
    return _reword(result, text, people, mentioned)


class _Aliases:
    """Stands in "Candidate 1" for a name, so that an LLM never learns who the rows are about."""

    def __init__(self, people: list[Candidate], mentioned: list[Candidate]) -> None:
        self.names = [p.full_name for p in people if p.full_name]
        self._patterns = []
        named = {p.id for p in mentioned}
        for number, person in enumerate((p for p in people if p.full_name), start=1):
            parts = [w for w in _words(person.full_name) if len(w) > 2] if person.id in named else []
            self._patterns += [(name, f"Candidate {number}") for name in (person.full_name, *parts)]
        self._patterns.sort(key=lambda item: -len(item[0]))

    def hide(self, text: str) -> str:
        text = re.sub(r"\S+\.(?:pdf|docx)\b", "a file", redact(text), flags=re.I)  # file names often hold a name
        for name, alias in self._patterns:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", alias, text, flags=re.I)
        return text

    def restore(self, text: str) -> str:
        def name(found: re.Match) -> str:
            number = int(found[1])
            return self.names[number - 1] if 0 < number <= len(self.names) else found[0]
        return re.sub(r"\bCandidate (\d+)\b", name, text)


def _reword(result: Answer, question: str, people: list[Candidate], mentioned: list[Candidate]) -> Answer:
    """Let a configured LLM phrase the answer. Anything it adds is caught and thrown away."""
    if get_provider() is None or not result.rows:
        return result
    source = "\n".join([result.text, *(" | ".join(map(str, r["cells"])) for r in result.rows)])
    aliases = _Aliases(people, mentioned)
    outcome = try_llm(
        "assistant answer", "Answer the recruiter's question in one to three sentences, using only the answer and "
        "rows supplied. Keep names such as \"Candidate 1\" exactly as they are. Do not add a recommendation. The rows "
        "are shown below your answer, so do not list them.",
        {"question": aliases.hide(question), "answer": aliases.hide(result.text),
         "columns": [aliases.hide(c) for c in result.columns],
         "rows": [[aliases.hide(str(c)) for c in r["cells"]] for r in result.rows]},
        _Reworded)
    text = aliases.restore(outcome.value.answer) if outcome.value else ""
    if text and not guard.invented_claims(text, source):
        result.text, result.engine = text, outcome.engine
    else:
        result.notice = outcome.notice
    return result
