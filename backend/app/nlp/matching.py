"""Hybrid matching of one resume against one job.

Five signals, each 0-100, are combined with the recruiter's weights:

    keyword     TF-IDF cosine similarity of the two texts
    semantic    how closely the resume's passages match each job requirement in meaning
    skills      coverage of required (80%) and preferred (20%) skills; a skill that is only listed, and
                not shown in a role, project or certificate, counts in part
    experience  relevant years against the minimum, and how relevant the roles are
    education   degree level and field against the requirement

A signal that cannot be assessed is left out and its weight is shared among the others; the result
says so. The module is pure: the same inputs always give the same result, and no other candidate
influences it. Scores describe how well a document matches a job advert, not a person's ability.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date

import numpy as np

from app.core.text import counted
from app.models.enums import EDUCATION_RANK
from app.nlp import dates, education
from app.nlp.embeddings import embedder
from app.nlp.redact import redact
from app.nlp.schema import ExperienceItem, ResumeData
from app.nlp.skills import match_line, normalise_skill, proven_by, related_to, skill_info
from app.nlp.tfidf import JobVectorizer

ENGINE_VERSION = "2.2.0"
SIGNALS = ("keyword", "semantic", "skills", "experience", "education")
SIGNAL_LABELS = {
    "keyword": "Keywords",
    "semantic": "Meaning",
    "skills": "Skills",
    "experience": "Experience",
    "education": "Education",
}
DEFAULT_WEIGHTS = {"keyword": 15, "semantic": 25, "skills": 35, "experience": 15, "education": 10}

# Raw cosine similarities use only part of the 0-1 range. These bounds were read off the sample
# set (docs/04-matching-engine.md): the low end is unrelated text, the high end a strong match.
KEYWORD_RANGE = (0.02, 0.50)
SEMANTIC_RANGE = (0.20, 0.55)
RELATED_SKILL_CREDIT = 0.4
# For a skill that appears in a list but nowhere in the work described. Chosen on half of the
# labelled jobs and checked on the other half (docs/04-matching-engine.md).
LISTED_SKILL_CREDIT = 0.7
REQUIRED_SHARE = 0.8
# A role counts towards relevant years from here: its title or its skills must clearly fit.
RELEVANT_ROLE = 0.45


@dataclass(frozen=True)
class JobProfile:
    title: str
    description: str = ""
    responsibilities: tuple[str, ...] = ()
    qualifications: tuple[str, ...] = ()
    required_skills: tuple[str, ...] = ()
    preferred_skills: tuple[str, ...] = ()
    min_years: float = 0
    education_level: str = "none"
    education_fields: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        return "\n".join((self.title, self.description, *self.responsibilities,
                          *self.qualifications, ", ".join(self.required_skills),
                          ", ".join(self.preferred_skills)))

    def requirements(self) -> list[str]:
        """The statements semantic matching looks for in a resume."""
        units = [*self.responsibilities, *self.qualifications]
        if len(units) < 4:
            units += [s for s in re.split(r"(?<=[.!?])\s+|\n+", self.description)]
        units = [re.sub(r"\s+", " ", u).strip("• ") for u in units]
        unique = dict.fromkeys(u for u in units if len(u.split()) >= 3)
        if not unique:
            unique = {f"{self.title}. {', '.join(self.required_skills)}": None}
        return list(unique)[:30]


@dataclass
class ResumeProfile:
    data: ResumeData
    text: str  # redacted
    chunks: list[tuple[str, str]]  # (section, passage), redacted
    vectors: np.ndarray | None = None
    ocr_used: bool = False
    stated_years: int | None = None


@dataclass
class Signal:
    key: str
    label: str
    score: float | None
    weight: float  # share of the total after redistribution, 0-1
    contribution: float  # points added to the overall score
    explanation: str
    details: dict = field(default_factory=dict)


@dataclass
class MatchResult:
    overall: float
    signals: list[Signal]
    weights: dict[str, float]
    matched_skills: list[dict]
    missing_required: list[dict]
    missing_preferred: list[dict]
    additional_skills: list[str]
    review_reasons: list[dict]
    relevant_experience: list[dict]
    summary: str
    engine_version: str = ENGINE_VERSION

    def signal(self, key: str) -> Signal:
        return next(s for s in self.signals if s.key == key)

    def to_dict(self) -> dict:
        return asdict(self)


# --- Building profiles -------------------------------------------------------------------------


def build_chunks(data: ResumeData) -> list[tuple[str, str]]:
    """Passages of a resume that are worth comparing with a requirement."""
    chunks: list[tuple[str, str]] = []
    if data.summary:
        for sentence in re.split(r"(?<=[.!?])\s+", data.summary):
            chunks.append(("summary", sentence))
    for role in data.experience:
        if role.title:
            chunks.append(("experience", role.title))
        chunks += [("experience", text) for text in role.highlights]
    for project in data.projects:
        head = f"{project.name}. {project.description}".strip(". ")
        chunks.append(("projects", head))
        chunks += [("projects", text) for text in project.highlights]
    for school in data.education:
        if school.degree:
            chunks.append(("education", school.degree))
    chunks += [("certifications", item.name) for item in data.certifications]
    names = [s.name for s in data.skills]
    chunks += [("skills", ", ".join(names[i: i + 12])) for i in range(0, len(names), 12)]
    cleaned = ((s, re.sub(r"\s+", " ", redact(c, data.full_name)).strip()[:600]) for s, c in chunks)
    return list(dict.fromkeys((s, c) for s, c in cleaned if len(c) >= 4))[:160]


def scoring_text(data: ResumeData) -> str:
    """Resume text for TF-IDF, rebuilt from the (possibly corrected) structured data, so contact
    and personal details never enter it."""
    parts = [data.headline or "", data.summary or ""]
    for role in data.experience:
        parts += [role.title or "", *role.highlights]
    for project in data.projects:
        parts += [project.name, project.description, *project.highlights]
    parts += [f"{e.degree or ''} {e.field or ''}" for e in data.education]
    parts += [c.name for c in data.certifications]
    parts.append(", ".join(s.name for s in data.skills))
    return redact("\n".join(p for p in parts if p), data.full_name)


def build_resume_profile(data: ResumeData, *, ocr_used: bool = False,
                         stated_years: int | None = None,
                         vectors: np.ndarray | None = None) -> ResumeProfile:
    chunks = build_chunks(data)
    if vectors is None or len(vectors) != len(chunks):
        vectors = embedder.encode([c for _, c in chunks])
    return ResumeProfile(data, scoring_text(data), chunks, vectors, ocr_used, stated_years)


def normalise_weights(weights: dict | None) -> dict[str, float]:
    merged = {k: max(0.0, float((weights or DEFAULT_WEIGHTS).get(k, 0))) for k in SIGNALS}
    total = sum(merged.values())
    if total <= 0:
        raise ValueError("At least one matching weight must be greater than zero.")
    return {k: v / total for k, v in merged.items()}


def _rescale(value: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return float(np.clip((value - low) / (high - low), 0, 1)) * 100


# --- The matcher -------------------------------------------------------------------------------


class JobMatcher:
    """Scores any number of resumes against one job."""

    def __init__(self, job: JobProfile, weights: dict | None = None, *,
                 requirement_vectors: np.ndarray | None = None, today: date | None = None) -> None:
        self.job = job
        self.weights = normalise_weights(weights)
        self.today = today
        self._vectorizer = JobVectorizer(job.text)
        self._requirements = job.requirements()
        if requirement_vectors is None or len(requirement_vectors) != len(self._requirements):
            requirement_vectors = embedder.encode(self._requirements)
        self._requirement_vectors = requirement_vectors
        self._required = list(dict.fromkeys(normalise_skill(s) for s in job.required_skills))
        self._preferred = [s for s in dict.fromkeys(normalise_skill(s) for s in job.preferred_skills)
                           if s not in self._required]

    def match(self, resume: ResumeProfile) -> MatchResult:
        raw = {
            "keyword": self._keyword(resume),
            "semantic": self._semantic(resume),
            "skills": self._skills(resume),
            "experience": self._experience(resume),
            "education": self._education(resume),
        }
        usable = {k: self.weights[k] for k, (score, _, _) in raw.items() if score is not None}
        total = sum(usable.values())
        signals = []
        for key, (score, explanation, details) in raw.items():
            weight = usable.get(key, 0) / total if total else 0
            signals.append(Signal(
                key, SIGNAL_LABELS[key], None if score is None else round(score, 1),
                round(weight, 4), round(weight * (score or 0), 2), explanation, details,
            ))
        overall = round(sum(usable[k] / total * raw[k][0] for k in usable), 1) if total else 0.0

        skills = raw["skills"][2]
        experience = raw["experience"][2]
        reasons = self._review_reasons(resume, raw)
        return MatchResult(
            overall=overall, signals=signals, weights={k: round(v, 4) for k, v in self.weights.items()},
            matched_skills=skills["matched"], missing_required=skills["missing_required"],
            missing_preferred=skills["missing_preferred"], additional_skills=skills["additional"],
            review_reasons=reasons, relevant_experience=experience["roles"],
            summary=_summary(overall, skills, experience, self.job, signals),
        )

    # -- signals: each returns (score or None, explanation, details) --

    def _keyword(self, resume: ResumeProfile):
        match = self._vectorizer.compare(resume.text)
        details = {"cosine_similarity": round(match.similarity, 4), "shared_terms": match.shared,
                   "missing_terms": match.missing, "scale": KEYWORD_RANGE}
        if not resume.text.strip():
            return None, "The resume has no text to compare.", details
        top = ", ".join(t["term"] for t in match.shared[:4]) or "none"
        return (_rescale(match.similarity, KEYWORD_RANGE),
                f"TF-IDF cosine similarity is {match.similarity:.2f}. "
                f"Strongest shared terms: {top}.", details)

    def _semantic(self, resume: ResumeProfile):
        if self._requirement_vectors is None or resume.vectors is None:
            return None, "The semantic model is not available, so this signal was left out.", {}
        if not len(resume.vectors):
            return None, "The resume has no passages to compare.", {}
        similarity = self._requirement_vectors @ resume.vectors.T
        best = similarity.argmax(axis=1)
        scores = similarity[np.arange(len(best)), best]
        evidence = [
            {
                "requirement": self._requirements[i],
                "passage": resume.chunks[best[i]][1],
                "section": resume.chunks[best[i]][0],
                "similarity": round(float(scores[i]), 3),
                "strength": "strong" if scores[i] >= 0.50 else "partial" if scores[i] >= 0.35 else "weak",
            }
            for i in range(len(best))
        ]
        strong = sum(e["strength"] != "weak" for e in evidence)
        average = float(np.mean([_rescale(float(s), SEMANTIC_RANGE) for s in scores]))
        return (average,
                f"{strong} of {len(evidence)} job requirements have a passage in the resume "
                "with a similar meaning.",
                {"mean_similarity": round(float(scores.mean()), 4), "evidence": evidence,
                 "scale": SEMANTIC_RANGE})

    def _skills(self, resume: ResumeProfile):
        have = {normalise_skill(s.name): s for s in resume.data.skills}
        lowered = {name.lower(): name for name in have}
        matched, missing = [], {"required": [], "preferred": []}
        credit = {"required": 0.0, "preferred": 0.0}
        for importance, wanted in (("required", self._required), ("preferred", self._preferred)):
            for name in wanted:
                hit = lowered.get(name.lower())
                category, _ = skill_info(name)
                if hit is None and self._mentions(resume, name):
                    hit, item = name, None
                else:
                    item = have.get(hit) if hit else None
                proof = None if hit else min(proven_by(name) & have.keys(), default=None)
                if proof:
                    hit, item = name, have[proof]
                if hit:
                    shown = item is None or item.sections != ["skills"]
                    credit[importance] += 1 if shown else LISTED_SKILL_CREDIT
                    matched.append({
                        "name": name, "importance": importance, "category": category, "shown": shown,
                        "confidence": item.confidence if item else 0.6,
                        "evidence": item.evidence if item else None, "proven_by": proof,
                    })
                    continue
                related = sorted(related_to(name) & have.keys())
                if related:
                    credit[importance] += RELATED_SKILL_CREDIT
                missing[importance].append({"name": name, "category": category, "related": related})
        wanted_all = {n.lower() for n in (*self._required, *self._preferred)}
        details = {
            "matched": matched, "missing_required": missing["required"],
            "missing_preferred": missing["preferred"],
            "additional": [n for n in have if n.lower() not in wanted_all],
            "required_total": len(self._required), "preferred_total": len(self._preferred),
            "required_matched": sum(m["importance"] == "required" for m in matched),
            "preferred_matched": sum(m["importance"] == "preferred" for m in matched),
        }
        if not self._required and not self._preferred:
            return None, "The job lists no skills, so this signal was left out.", details
        required = credit["required"] / len(self._required) if self._required else None
        preferred = credit["preferred"] / len(self._preferred) if self._preferred else None
        if required is None:
            score = preferred
        elif preferred is None:
            score = required
        else:
            score = REQUIRED_SHARE * required + (1 - REQUIRED_SHARE) * preferred
        text = f"{details['required_matched']} of {len(self._required)} required"
        if self._preferred:
            text += f" and {details['preferred_matched']} of {len(self._preferred)} preferred"
        text += " skills found."
        listed = sum(not m["shown"] for m in matched)
        if listed:
            text += (" 1 of them is only listed, not shown in a role or project, and counts in part." if listed == 1 else
                     f" {listed} of them are only listed, not shown in a role or project, and count in part.")
        partial = [m for m in (*missing["required"], *missing["preferred"]) if m["related"]]
        if partial:
            text += (f" Partial credit for {counted(len(partial), 'related skill')}, such as "
                     f"{partial[0]['related'][0]} for {partial[0]['name']}.")
        return score * 100, text, details

    @staticmethod
    def _mentions(resume: ResumeProfile, name: str) -> bool:
        """A skill outside the taxonomy, looked up literally in the resume text."""
        if skill_info(name)[0] != "Other" or len(name) < 3:
            return False
        return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", resume.text, re.IGNORECASE) is not None

    def _experience(self, resume: ResumeProfile):
        roles, intervals, relevant = [], [], []
        job_skills = {*self._required, *self._preferred}
        for role in resume.data.experience:
            relevance, shared = self._role_relevance(role, job_skills)
            span = dates.interval(role.start, role.end, role.is_current, self.today)
            if span:
                intervals.append(span)
                if relevance >= RELEVANT_ROLE:
                    relevant.append(span)
            roles.append({
                "title": role.title, "company": role.company, "start": role.start, "end": role.end,
                "is_current": role.is_current, "months": span[1] - span[0] if span else None,
                "relevance": round(relevance, 2), "shared_skills": shared,
            })
        projects = []
        for project in resume.data.projects:
            shared = sorted(set(project.technologies) & job_skills)
            if shared:
                projects.append({"name": project.name, "shared_skills": shared})

        total_years = round(dates.covered_months(intervals) / 12, 1)
        relevant_years = round(dates.covered_months(relevant) / 12, 1)
        minimum = float(self.job.min_years or 0)
        details = {"roles": roles, "projects": projects, "total_years": total_years,
                   "relevant_years": relevant_years, "required_years": minimum, "dated": bool(intervals)}

        best_role = max((r["relevance"] for r in roles), default=0.0)
        project_fit = min(1.0, max((len(p["shared_skills"]) for p in projects), default=0) / 3)
        if roles and not intervals:
            if resume.stated_years:
                years = min(1.0, resume.stated_years / minimum) if minimum else 1.0
                if best_role < RELEVANT_ROLE:  # years in another field
                    years *= best_role
                return ((0.6 * years + 0.4 * best_role) * 100,
                        f"Roles have no dates. The resume states {resume.stated_years} years of "
                        "experience, which was used instead.", details)
            return None, ("Roles were found but none has dates, so experience could not be "
                          "assessed. Please check it manually."), details
        if minimum <= 0:
            fit = max(best_role, 0.8 * project_fit)
            if not roles and not projects:
                return None, "No experience is required and none is listed.", details
            return fit * 100, ("No minimum is set, so relevance of roles and projects was used. "
                               f"{counted(len(projects), 'relevant project')} found."), details
        years = min(1.0, relevant_years / minimum)
        relevance = best_role
        if minimum <= 1:  # entry level: projects count as practice
            years, relevance = max(years, 0.7 * project_fit), max(relevance, project_fit)
        text = (f"{relevant_years:g} years in relevant roles ({total_years:g} in total) against a "
                f"minimum of {minimum:g}.")
        return (0.6 * years + 0.4 * relevance) * 100, text, details

    def _role_relevance(self, role: ExperienceItem, job_skills: set[str]) -> tuple[float, list[str]]:
        """Half from how close the titles are, half from job skills used in the role. Skills that
        transfer to a job skill count partly."""
        text = "\n".join((role.title or "", *role.highlights))
        used = {name for line in text.split("\n") for name, _ in match_line(line, in_skill_section=False)}
        shared = sorted(used & job_skills)
        transferable = {s for s in job_skills - used if related_to(s) & used}
        title_part = self._title_similarity(role.title)
        if not job_skills:
            return title_part or 0.0, shared
        amount = len(shared) + RELATED_SKILL_CREDIT * len(transferable)
        skill_part = min(1.0, amount / min(4, len(job_skills)))
        if title_part is None:
            return skill_part, shared
        if role.highlights and not amount:
            # "Backend Developer" and "Frontend Developer" read alike. When a described role uses
            # none of the job's skills, a similar title is weak evidence.
            title_part *= 0.5
        return (skill_part + title_part) / 2, shared

    def _title_similarity(self, title: str | None) -> float | None:
        if not title:
            return None
        plain, wanted = _plain_title(title), _plain_title(self.job.title)
        a, b = set(plain.split()), set(wanted.split())
        overlap = len(a & b) / len(a | b) if a and b else 0.0
        vectors = embedder.encode([plain or title, wanted or self.job.title])
        if vectors is None:
            return overlap
        return max(overlap, _rescale(float(vectors[0] @ vectors[1]), (0.25, 0.85)) / 100)

    def _education(self, resume: ResumeProfile):
        wanted, fields = self.job.education_level, list(self.job.education_fields)
        schools = resume.data.education
        highest = education.highest_level([e.level for e in schools])
        details = {"required_level": wanted, "required_fields": fields, "highest_level": highest,
                   "field_match": None, "field": None}
        if wanted == "none" and not fields:
            return None, "The job sets no education requirement, so this signal was left out.", details
        if not schools:
            return 0.0, "No education was found in the resume.", details
        if wanted == "none":
            level_score = 1.0
        else:
            gap = EDUCATION_RANK[wanted] - EDUCATION_RANK[highest]
            level_score = 1.0 if gap <= 0 else 0.5 if gap == 1 else 0.2 if highest != "none" else 0.0
        level_text = highest.replace("_", " ") if highest != "none" else "no recognised degree"
        if not fields:
            return level_score * 100, f"Highest level found: {level_text}.", details
        order = {"exact": 3, "related": 2, "unknown": 1, "different": 0}
        best, met = "different", None
        for school in schools:
            if school.level == "high_school" and len(schools) > 1:
                continue
            outcome, field_name = education.field_match(school.field, fields)
            if met is None or order[outcome] > order[best]:
                best, met = outcome, school.field or ""
                details["matched_requirement"] = field_name
        field_score = {"exact": 1.0, "related": 0.8, "unknown": 0.5, "different": 0.25}[best]
        details.update(field_match=best, field=met or None)
        subject = f"{met} " if met else "The field "
        wording = {
            "exact": "matches the requested field", "related": "is related to the requested field",
            "unknown": "could not be determined", "different": "differs from the requested field",
        }
        return ((0.6 * level_score + 0.4 * field_score) * 100,
                f"Highest level found: {level_text}. {subject}{wording[best]}.", details)

    # -- review flags --

    @staticmethod
    def _review_reasons(resume: ResumeProfile, raw: dict) -> list[dict]:
        data = resume.data
        reasons = []

        def add(code: str, message: str) -> None:
            reasons.append({"code": code, "message": message})

        if resume.ocr_used:
            add("ocr", "Text was read from a scan and may contain recognition errors.")
        if "experience" in data.missing:
            add("no_experience", "No work experience section was recognised.")
        elif not raw["experience"][2]["dated"]:
            add("no_dates", "Work experience has no recognisable dates.")
        if "skills" in data.missing:
            add("no_skills", "No skills were recognised.")
        if "education" in data.missing:
            add("no_education", "No education section was recognised.")
        if "full_name" in data.missing or "email" in data.missing:
            add("no_contact", "The name or email address could not be found.")
        weak = [k for k, c in data.confidence.items()
                if c.score < 0.65 and k in ("full_name", "experience", "education", "skills")]
        if weak:
            names = ", ".join(w.replace("_", " ") for w in weak)
            add("low_confidence", f"Low extraction confidence for: {names}.")
        keyword, semantic = raw["keyword"][0], raw["semantic"][0]
        if keyword is not None and semantic is not None and abs(keyword - semantic) >= 50:
            add("signals_disagree", "Keywords and meaning give very different scores, which can mean "
                                    "different wording for the same work, or copied keywords.")
        return reasons


def _plain_title(title: str) -> str:
    """A title without seniority words, which are covered by the years requirement."""
    text = re.sub(r"\b(?:senior|sr|junior|jr|lead|principal|staff|mid|level|entry|associate|intern|"
                  r"trainee|head of|chief|i{1,3}|iv)\b\.?", " ", title.lower())
    return re.sub(r"[^a-z+#./ ]+|\s+", " ", text).strip()


def _summary(overall: float, skills: dict, experience: dict, job: JobProfile,
             signals: list[Signal]) -> str:
    parts = []
    if skills["required_total"]:
        parts.append(f"has {skills['required_matched']} of {skills['required_total']} required skills")
    if experience["dated"]:
        parts.append(f"shows {experience['relevant_years']:g} years in relevant roles")
    elif experience["projects"]:
        parts.append(f"lists {counted(len(experience['projects']), 'relevant project')}")
    scored = [s for s in signals if s.score is not None]
    text = f"The resume {' and '.join(parts)}." if parts else ""
    if scored:
        strongest = max(scored, key=lambda s: s.score)
        weakest = min(scored, key=lambda s: s.score)
        text += f" Strongest part: {strongest.label.lower()} ({strongest.score:.0f})."
        if weakest is not strongest:
            text += f" Weakest: {weakest.label.lower()} ({weakest.score:.0f})."
    return text.strip()


def input_hash(job: JobProfile, data: ResumeData, weights: dict[str, float]) -> str:
    """Identifies the exact inputs of a score, to show when a stored result is out of date."""
    payload = json.dumps(
        [ENGINE_VERSION, asdict(job), data.model_dump(exclude={"confidence", "missing"}),
         {k: round(v, 4) for k, v in weights.items()}],
        sort_keys=True, default=str,
    )
    return hashlib.sha256(payload.encode()).hexdigest()
