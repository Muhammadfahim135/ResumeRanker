"""Explainable resume analysis: ten areas, each a list of concrete checks.

There is no overall "quality score". Every statement can be traced to a check that passed or not.
"""

import re

from app.ai.writing import review_bullet
from app.core.text import counted
from app.nlp.matching import MatchResult
from app.nlp.schema import ResumeData

STRONG, ADEQUATE, NEEDS_WORK, MISSING = "strong", "adequate", "needs_work", "missing"


def _check(label: str, passed: bool, detail: str, advice: str | None = None) -> dict:
    return {"label": label, "passed": passed, "detail": detail, "advice": None if passed else advice}


def _area(key: str, label: str, checks: list[dict], *, missing: bool = False) -> dict:
    passed = sum(c["passed"] for c in checks)
    if missing:
        status = MISSING
    elif passed == len(checks):
        status = STRONG
    else:
        status = ADEQUATE if passed * 2 >= len(checks) else NEEDS_WORK
    return {"key": key, "label": label, "status": status, "passed": passed, "total": len(checks),
            "checks": checks}


def analyse(data: ResumeData, raw_text: str, page_count: int | None,
            match: MatchResult | None = None, job_title: str | None = None) -> dict:
    words = len(re.findall(r"\w+", raw_text))
    bullets = [b for role in data.experience for b in role.highlights]
    reviews = [review_bullet(b) for b in bullets]
    with_metric = sum(r.has_metric for r in reviews)
    with_action = sum(r.starts_with_action for r in reviews)
    technical = [s for s in data.skills if s.kind == "technical"]
    soft = [s for s in data.skills if s.kind == "soft"]
    demonstrated = [s for s in technical if {"experience", "projects"} & set(s.sections)]
    areas = []

    core = [s for s in ("experience", "education", "skills") if s in data.sections_found]
    areas.append(_area("structure", "Resume structure", [
        _check("Has the core sections", len(core) == 3,
               f"Headings found: {', '.join(core) or 'none of experience, education and skills'}.",
               "Use plain headings: Experience, Education and Skills."),
        _check("Is a readable length", 180 <= words <= 1100,
               f"About {words} words on {counted(page_count or 1, 'page')}.",
               "Aim for one or two pages: roughly 300 to 900 words."),
        _check("Lists contact details", bool(data.email and data.phone),
               "Email and phone found." if data.email and data.phone else
               f"Missing: {', '.join(n for n, v in (('email', data.email), ('phone', data.phone)) if not v)}.",
               "Put an email address and phone number at the top."),
    ]))

    summary_words = len((data.summary or "").split())
    summary_skills = [s for s in data.skills if "summary" in s.sections]
    areas.append(_area("summary", "Professional summary", [
        _check("Is a focused length", 20 <= summary_words <= 90, f"{summary_words} words.",
               "Keep it to two to four sentences."),
        _check("Names concrete skills", len(summary_skills) >= 2,
               f"Mentions {counted(len(summary_skills), 'recognised skill')}.",
               "Name the two or three skills that matter most for the target role."),
        _check("Avoids first person", not re.search(r"\b(?:I|my|me)\b", data.summary or ""),
               "Reads in resume style." if data.summary else "No summary.",
               "Drop \"I\" and \"my\"."),
    ], missing=not data.summary))

    share = len(demonstrated) / len(technical) if technical else 0
    areas.append(_area("skills", "Technical and professional skills", [
        _check("Lists enough skills", len(technical) >= 6,
               f"{len(technical)} technical and {len(soft)} soft skills recognised.",
               "List the tools and methods you can discuss in an interview."),
        _check("Shows skills in use", share >= 0.4,
               f"{len(demonstrated)} of {len(technical)} appear in experience or projects, not only in a list.",
               "Mention key skills inside the work or project where you used them."),
    ], missing=not data.skills))

    dated = sum(bool(e.start) for e in data.experience)
    detailed = sum(len(e.highlights) >= 2 for e in data.experience)
    count = len(data.experience)
    areas.append(_area("experience", "Relevant experience", [
        _check("Every role has dates", bool(count) and dated == count, f"{dated} of {count} roles have dates.",
               "Add start and end months to every role."),
        _check("Every role names title and employer",
               bool(count) and all(e.title and e.company for e in data.experience),
               f"{sum(bool(e.title and e.company) for e in data.experience)} of {count} roles are complete.",
               "Give the job title and the employer for each role."),
        _check("Roles are described", bool(count) and detailed == count,
               f"{detailed} of {count} roles have two or more points.",
               "Describe each role with two to six points."),
    ], missing=not count))

    areas.append(_area("achievements", "Achievement descriptions", [
        _check("Points start with action verbs", bool(reviews) and with_action >= 0.6 * len(reviews),
               f"{with_action} of {counted(len(reviews), 'point')} start with an action verb.",
               "Start points with what was done: built, led, reduced."),
        _check("Results are measurable", bool(reviews) and with_metric >= 0.35 * len(reviews),
               f"{with_metric} of {counted(len(reviews), 'point')} include a number.",
               "Add real figures where you have them: volume, time, money or percentage."),
    ], missing=not reviews))

    areas.append(_area("education", "Education", [
        _check("Degree is recognisable", any(e.level != "none" for e in data.education),
               f"{counted(len(data.education), 'degree')} found.",
               "State the full degree name and field."),
        _check("Institution is named", any(e.institution for e in data.education),
               next((e.institution for e in data.education if e.institution), "No institution found."),
               "Name the institution."),
    ], missing=not data.education))

    areas.append(_area("certifications", "Certifications", [
        _check("Certifications listed", bool(data.certifications),
               f"{counted(len(data.certifications), 'certification')} found.",
               "If you hold any that relate to the role, list them with issuer and year."),
    ], missing=not data.certifications))

    described = sum(bool(p.technologies) for p in data.projects)
    areas.append(_area("projects", "Projects", [
        _check("Projects listed", bool(data.projects), f"{counted(len(data.projects), 'project')} found.",
               "Add one or two projects that show relevant skills."),
        _check("Projects name their tools", bool(data.projects) and described == len(data.projects),
               f"{described} of {len(data.projects)} name recognised skills.",
               "Say which tools or methods each project used."),
    ], missing=not data.projects))

    if match:
        skills = match.signal("skills").details
        semantic = match.signal("semantic").details.get("evidence", [])
        covered = sum(e["strength"] != "weak" for e in semantic)
        checks = [_check(
            "Covers the required skills",
            skills["required_total"] == 0 or skills["required_matched"] >= 0.7 * skills["required_total"],
            f"{skills['required_matched']} of {skills['required_total']} required skills found.",
            "Missing: " + ", ".join(m["name"] for m in match.missing_required[:6]) + ".")]
        if semantic:
            checks.append(_check(
                "Speaks to the job's requirements", covered >= 0.6 * len(semantic),
                f"{covered} of {len(semantic)} requirements have a similar passage in the resume.",
                "Describe work that relates to the requirements without a match."))
        areas.append(_area("relevance", f"Relevance to {job_title or 'the job'}", checks))

    labels = {"full_name": "name", "email": "email address", "phone": "phone number",
              "summary": "professional summary", "skills": "skills", "experience": "work experience",
              "education": "education"}
    absent = [labels[m] for m in data.missing]
    areas.append(_area("completeness", "Missing information", [
        _check("Nothing essential is missing", not absent,
               "All essential details were found." if not absent else f"Not found: {', '.join(absent)}.",
               f"Add: {', '.join(absent)}."),
    ]))

    failed = [(a, c) for a in areas for c in a["checks"] if not c["passed"]]
    strengths = [f"{a['label']}: {c['detail']}" for a in areas if a["status"] in (STRONG, ADEQUATE)
                 for c in a["checks"] if c["passed"]]
    order = {MISSING: 0, NEEDS_WORK: 1, ADEQUATE: 2}
    failed.sort(key=lambda pair: order.get(pair[0]["status"], 3))
    optional = {"certifications", "projects"}
    return {
        "areas": areas,
        "strengths": strengths[:8],
        "weaknesses": [f"{a['label']}: {c['detail']}" for a, c in failed if a["key"] not in optional][:8],
        "recommendations": [
            {"area": a["label"], "text": c["advice"], "optional": a["key"] in optional}
            for a, c in failed if c["advice"]
        ],
        "indicators": {
            "checks_passed": sum(a["passed"] for a in areas), "checks_total": sum(a["total"] for a in areas),
            "word_count": words, "bullet_count": len(reviews), "bullets_with_metric": with_metric,
            "bullets_with_action_verb": with_action, "skills_total": len(data.skills),
            "skills_demonstrated": len(demonstrated),
        },
        "skill_coverage": match.signal("skills").score if match else None,
        "experience_relevance": match.signal("experience").score if match else None,
        "missing_information": absent,
    }
