"""Resume improvement suggestions that never add facts."""

from pydantic import BaseModel

from app.ai import guard
from app.ai.provider import BUILT_IN, try_llm
from app.ai.writing import PLACEHOLDER, review_bullet
from app.core.text import counted
from app.nlp import dates
from app.nlp.matching import MatchResult
from app.nlp.redact import redact
from app.nlp.schema import ResumeData


class _Rewrite(BaseModel):
    index: int
    text: str


class _LLMImprovement(BaseModel):
    summary: str
    bullets: list[_Rewrite]


def experience_years(data: ResumeData) -> int:
    return (dates.total_months(data.experience) or 0) // 12


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def factual_summary(data: ResumeData, wanted: list[str] = ()) -> str | None:
    """A summary assembled only from extracted facts, leading with skills the job asks for."""
    technical = [s for s in data.skills if s.kind == "technical"]
    technical.sort(key=lambda s: (s.name not in wanted, -s.confidence))
    top = [s.name for s in technical[:4]]
    title = data.headline or next((e.title for e in data.experience if e.title), None)
    if not title or not top:
        return None
    years = experience_years(data)
    title = title.rstrip(".")
    # The years are for all roles together, so they are not claimed for any single skill.
    sentences = ([f"{title} with {years}+ {'year' if years == 1 else 'years'} of experience.", f"Works with {_join(top)}."]
                 if years >= 1 else [f"{title} with hands-on experience in {_join(top)}."])
    current = next((e for e in data.experience if e.company), None)
    if current:
        verb = "Currently" if current.is_current else "Most recently"
        sentences.append(f"{verb} {current.title or 'working'} at {current.company}.")
    best = next((b for e in data.experience for b in e.highlights
                 if (r := review_bullet(b)).has_metric and r.starts_with_action and len(b.split()) <= 30), None)
    if best:
        sentences.append(best.rstrip(". ") + ".")
    degree = next((e for e in data.education if e.level in ("bachelor", "master", "doctorate")), None)
    if degree and degree.degree:
        sentences.append(f"Holds {degree.degree.rstrip('.')}.")
    return " ".join(sentences)


def improve(data: ResumeData, match: MatchResult | None = None, job_title: str | None = None) -> dict:
    wanted = [m["name"] for m in match.matched_skills] if match else []
    bullets, position = [], 0
    for role_index, role in enumerate(data.experience):
        for text in role.highlights:
            review = review_bullet(text)
            bullets.append({
                "index": position, "role_index": role_index,
                "role": " at ".join(p for p in (role.title, role.company) if p) or "Role",
                "original": review.original, "issues": review.issues, "suggestion": review.suggestion,
                "strong": review.is_strong,
            })
            position += 1

    summary = factual_summary(data, wanted)
    engine, notice, discarded = BUILT_IN, None, 0
    weak = [b for b in bullets if not b["strong"]][:25]
    outcome = try_llm(
        "resume improvement",
        "Rewrite the professional summary (two to four sentences, no first person) and each weak "
        "bullet point (start with an action verb, at most 25 words). Keep every fact exactly as "
        f"given. Where a result is not stated, end the bullet with: {PLACEHOLDER}. Return each "
        "bullet with its index.",
        {
            "target_job": job_title, "summary": redact(data.summary or "", data.full_name),
            "facts_for_summary": redact(summary or "", data.full_name),
            "skills": [s.name for s in data.skills],
            "bullets": [{"index": b["index"], "role": b["role"], "text": redact(b["original"], data.full_name)}
                        for b in weak],
        },
        _LLMImprovement,
    )
    notice = outcome.notice
    if outcome.value:
        engine = outcome.engine
        source = guard.source_text(data)
        years = {str(experience_years(data))}
        if guard.invented_claims(outcome.value.summary, source, allowed_numbers=years):
            discarded += 1
        else:
            summary = outcome.value.summary
        by_index = {b["index"]: b for b in weak}
        for item in outcome.value.bullets:
            bullet = by_index.get(item.index)
            if bullet is None:
                continue
            if guard.invented_claims(item.text.replace(PLACEHOLDER, ""), source):
                discarded += 1
            else:
                bullet["suggestion"] = item.text
        if discarded:
            notice = (f"{counted(discarded, 'AI suggestion')} contained claims that are not in the resume and "
                      "were replaced by the built-in version.")

    sections = [
        {"section": name, "reason": reason}
        for name, present, reason in (
            ("Professional summary", data.summary, "Recruiters read it first."),
            ("Skills", "skills" in data.sections_found, "A list makes skills easy to find."),
            ("Work experience", data.experience, "It carries the most weight for most jobs."),
            ("Education", data.education, "Many jobs check for a degree level."),
            ("Projects", data.projects, "Projects show skills in use, especially early in a career."),
            ("Certifications", data.certifications, "Add them if you hold any that relate to the role."),
        ) if not present
    ]
    keywords = []
    if match:
        keywords = [{"keyword": m["name"], "importance": importance, "related": m["related"]}
                    for importance, group in (("required", match.missing_required),
                                              ("preferred", match.missing_preferred)) for m in group]
        known = {k["keyword"].lower() for k in keywords}
        keywords += [{"keyword": t["term"], "importance": "mentioned", "related": []}
                     for t in match.signal("keyword").details["missing_terms"][:10]
                     if t["term"] not in known]
    return {
        "engine": engine, "notice": notice, "job_title": job_title,
        "summary": {"original": data.summary, "suggestion": summary if summary != data.summary else None},
        "bullets": bullets,
        "weak_count": sum(not b["strong"] for b in bullets),
        "missing_sections": sections,
        "keywords": keywords,
        "placeholder": PLACEHOLDER,
    }
