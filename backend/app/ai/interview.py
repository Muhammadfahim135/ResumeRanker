"""Interview questions built from a candidate's resume and a job.

Each question records the resume or job fact it is based on. Guidance describes what a good answer
covers; nothing here scores the person or their personality.
"""

from pydantic import BaseModel

from app.ai.guard import invented_claims, source_text
from app.ai.provider import BUILT_IN, try_llm
from app.ai.writing import HAS_NUMBER, review_bullet
from app.nlp.matching import JobProfile, MatchResult
from app.nlp.redact import redact
from app.nlp.schema import ResumeData

CATEGORIES = ("technical", "hr", "behavioral", "scenario", "project")

# (question, criteria, guidance) per skill category; {s} is the skill.
_TECHNICAL = {
    "Programming Languages": [
        ("Describe a performance or memory problem you solved in {s}. How did you find the cause?",
         ["Names a profiling or measuring step", "Explains the cause, not only the fix", "Compares before and after"],
         "A good answer starts from a symptom, shows how it was measured, and explains why the fix worked."),
        ("How do you structure a medium-sized {s} codebase so that others can change it safely?",
         ["Separates responsibilities", "Covers testing", "Mentions trade-offs"],
         "Look for module boundaries, dependency direction, tests at the right level and review habits."),
    ],
    "Frontend": [
        ("How do you decide where state should live in a {s} interface?",
         ["Separates server data from interface state", "Avoids duplicated state", "Gives a concrete example"],
         "A good answer keeps state close to where it is used and explains when sharing it is worthwhile."),
        ("A page built with {s} feels slow on a mid-range phone. How do you investigate?",
         ["Measures first", "Considers network, script and rendering", "Prioritises by user impact"],
         "Expect profiling tools, bundle size, image handling and unnecessary rendering to come up."),
    ],
    "Backend": [
        ("Walk through how you would design an endpoint in {s} that must handle retries without duplicate effects.",
         ["Explains idempotency", "Covers validation and error responses", "Considers concurrent requests"],
         "Look for idempotency keys or unique constraints, clear status codes and transaction boundaries."),
        ("What do you check before releasing a change to a {s} service that other teams depend on?",
         ["Backwards compatibility", "Tests and monitoring", "Rollback plan"],
         "A good answer covers versioning, staged release and how a problem would be noticed."),
    ],
    "Databases": [
        ("A query in {s} became slow as the table grew. How do you diagnose and fix it?",
         ["Reads the query plan", "Knows when an index helps or hurts", "Verifies the result"],
         "Expect a query plan, index choice, row estimates and possibly partitioning or a rewrite."),
        ("How would you change a large, busy {s} table without downtime?",
         ["Splits the change into safe steps", "Considers locks", "Plans a way back"],
         "Look for additive changes, backfilling in batches and switching over at the end."),
    ],
    "Cloud": [
        ("Describe a system you ran on {s}. What would you change about its design today?",
         ["Justifies service choices", "Considers cost and failure", "Reflects honestly"],
         "A good answer names specific services, why they were chosen and what the trade-offs turned out to be."),
    ],
    "DevOps": [
        ("How do you use {s} to make deployments safe to repeat and easy to undo?",
         ["Covers automation", "Explains rollback", "Mentions secrets or configuration"],
         "Look for immutable builds, health checks, staged rollout and separate configuration."),
    ],
    "Data Analysis": [
        ("Tell me about an analysis you did with {s} that changed a decision. How did you check it was right?",
         ["States the question clearly", "Checks data quality", "Explains limits to non-specialists"],
         "A good answer links the question, the method, a sanity check and the decision that followed."),
        ("Two reports built with {s} show different totals for the same measure. What do you do?",
         ["Compares definitions first", "Traces data to its source", "Communicates while investigating"],
         "Expect filters, time zones, duplicates and differing definitions to be considered."),
    ],
    "Data Engineering": [
        ("How do you make a {s} pipeline safe to re-run after a failure half way through?",
         ["Explains idempotent steps", "Covers monitoring", "Handles late or duplicate data"],
         "Look for partitioned writes, checkpoints, data checks and alerts."),
    ],
    "AI & Machine Learning": [
        ("How did you evaluate a model you built with {s}, and why was that the right measure?",
         ["Links the metric to the goal", "Uses a proper hold-out", "Discusses errors and bias"],
         "A good answer explains the baseline, data leakage risks and what kinds of mistakes mattered."),
        ("A model built with {s} performs worse in production than in testing. Where do you look?",
         ["Compares input distributions", "Checks feature computation", "Proposes monitoring"],
         "Expect data drift, differing preprocessing, leakage and feedback loops."),
    ],
    "Testing & QA": [
        ("What would you test with {s}, and what would you leave to another kind of test?",
         ["Understands test levels", "Weighs speed against confidence", "Handles unstable tests"],
         "Look for a reasoned split between unit, integration and end-to-end tests."),
    ],
    "Security": [
        ("Describe a risk you found through {s} and how you got it fixed.",
         ["Rates severity sensibly", "Works with the owning team", "Verifies the fix"],
         "A good answer covers impact, likelihood, communication and follow-up."),
    ],
    "Design": [
        ("Show how you used {s} to go from a user problem to a tested design.",
         ["Starts from evidence", "Explores alternatives", "Changes the design after feedback"],
         "Look for research, iteration and a reason for each major decision."),
    ],
    "Marketing": [
        ("Tell me about a {s} effort that underperformed. What did you change?",
         ["Uses the right measures", "Tests one change at a time", "Reports honestly"],
         "A good answer names a goal, the numbers, the hypothesis and what happened next."),
        ("How would you plan the first 90 days of {s} for a product with little data?",
         ["Defines the audience", "Sets measurable goals", "Prioritises within a budget"],
         "Expect research, a small set of experiments and clear stopping rules."),
    ],
    "Sales & Customer": [
        ("Describe a difficult customer situation where {s} made the difference.",
         ["Listens before proposing", "Stays honest about limits", "Follows through"],
         "Look for the customer's goal, the steps taken and the outcome."),
    ],
    "Finance & Accounting": [
        ("How do you make sure work involving {s} is accurate when deadlines are tight?",
         ["Uses controls and reconciliations", "Prioritises material items", "Documents judgement"],
         "A good answer covers checks, review, materiality and an audit trail."),
    ],
    "Human Resources": [
        ("Describe how you handled a sensitive case involving {s}.",
         ["Protects confidentiality", "Applies policy fairly", "Documents decisions"],
         "Look for fairness, listening to everyone involved and following the law and policy."),
    ],
    "Operations & Project Management": [
        ("Tell me about a time a plan involving {s} slipped. How did you bring it back?",
         ["Finds the cause", "Communicates early", "Adjusts scope or resources deliberately"],
         "A good answer shows early signals, honest communication and a changed plan."),
    ],
    "Healthcare": [
        ("Describe how you keep {s} safe and well documented during a busy shift.",
         ["Prioritises patient safety", "Follows protocol", "Communicates at handover"],
         "Look for checks, escalation and complete records."),
    ],
}
_DEFAULT_TECHNICAL = [
    ("Describe the most demanding work you have done with {s}. What was your own part in it?",
     ["Is specific about their role", "Explains decisions", "Describes the result"],
     "A good answer separates personal contribution from the team's and explains why choices were made."),
]
_HR = [
    ("What interests you about the {title} role, and what would you want to know before accepting it?",
     ["Connects the role to their goals", "Shows they read the advert", "Asks useful questions"],
     "Any sincere reason is fine. Use it to learn what matters to the candidate.", "The advertised role"),
    ("Which working arrangements and notice period should we plan for?",
     ["Gives practical details"],
     "Keep to availability and logistics. Do not ask about family, health, age, religion or origin.",
     "Practical planning"),
    ("What do you need from a manager and a team to do your best work?",
     ["Gives concrete examples", "Reflects on past teams"],
     "Compare the answer with how the team works, and tell the candidate honestly where it differs.",
     "Working together"),
]
_BEHAVIORAL = {
    "Leadership": "Tell me about a time you had to lead people who did not report to you.",
    "Communication": "Tell me about a time you had to explain something complex to people outside your field.",
    "Teamwork": "Tell me about a disagreement in a team and how you worked through it.",
    "Problem Solving": "Tell me about a problem you solved after the first approach failed.",
    "Mentoring": "Tell me about someone you helped to improve. What did you do differently for them?",
    "Time Management": "Tell me about a week when everything was urgent. How did you decide what to do first?",
    "Adaptability": "Tell me about a time priorities changed halfway through your work.",
    "Attention to Detail": "Tell me about a mistake you caught, or missed, and what you changed afterwards.",
    "Conflict Resolution": "Tell me about a conflict you helped to settle.",
}
_STAR = ["Describes a real situation", "Is clear about their own actions", "States the outcome",
         "Says what they learned"]


class _LLMQuestion(BaseModel):
    category: str
    difficulty: str
    question: str
    based_on: str
    evaluation_criteria: list[str]
    answer_guidance: str


class _LLMQuestions(BaseModel):
    questions: list[_LLMQuestion]


def _question(category, difficulty, question, based_on, criteria, guidance) -> dict:
    return {"category": category, "difficulty": difficulty, "question": question, "based_on": based_on,
            "evaluation_criteria": list(criteria), "answer_guidance": guidance}


def _technical(match: MatchResult, difficulty: str) -> list[dict]:
    questions, used = [], {}
    ordered = sorted(match.matched_skills, key=lambda m: (m["importance"] != "required", -m["confidence"]))
    for skill in ordered:
        category = skill["category"]
        if category == "Soft Skills" or len(questions) >= 6:
            continue
        bank = _TECHNICAL.get(category, _DEFAULT_TECHNICAL)
        turn = used.get(category, 0)
        if turn >= len(bank):
            continue
        used[category] = turn + 1
        text, criteria, guidance = bank[turn]
        based = f"Resume: {skill['evidence']}" if skill["evidence"] else f"Resume lists {skill['name']}"
        questions.append(_question("technical", difficulty, text.format(s=skill["name"]), based, criteria, guidance))
    for gap in match.missing_required[:3]:
        name, related = gap["name"], gap["related"]
        if related:
            text = f"Your resume shows {related[0]}. This role uses {name}. What would carry over, and what would you need to learn?"
        else:
            text = f"This role uses {name}, which your resume does not mention. What experience do you have with it or something similar?"
        questions.append(_question(
            "technical", "foundation", text, f"Job requires {name}; it was not found in the resume",
            ["Is honest about the gap", "Relates existing knowledge", "Has a realistic way to learn"],
            "The resume may simply leave this out. Give the candidate a fair chance to describe it."))
    return questions


def _projects(data: ResumeData) -> list[dict]:
    questions = []
    for project in data.projects[:3]:
        tools = f" with {', '.join(project.technologies[:3])}" if project.technologies else ""
        questions.append(_question(
            "project", "intermediate",
            f"Walk me through {project.name}. What was the hardest decision, and what would you do differently now?",
            f"Resume project: {project.name}{tools}",
            ["Explains the goal and users", "Is clear about their own part", "Discusses trade-offs"],
            "Look for reasoning behind decisions. Size and popularity of the project matter less."))
    results = [(role, text) for role in data.experience for text in role.highlights
               if HAS_NUMBER.search(text) and review_bullet(text).starts_with_action]
    for role, text in results[: 4 - len(questions)]:
        where = f" at {role.company}" if role.company else ""
        questions.append(_question(
            "project", "advanced", f"You wrote: \"{text.rstrip('.')}\"{where}. How was that measured, and what was your part in it?",
            f"Resume, {role.title or 'work experience'}: {text}",
            ["Explains how the figure was obtained", "Credits others fairly", "Describes the main obstacles"],
            "A good answer explains the starting point, the method of measuring and the candidate's own contribution."))
    return questions


def _scenarios(job: JobProfile, difficulty: str) -> list[dict]:
    questions = []
    frames = ("In your first month you are asked to do the following: \"{r}\". What would you do in the first week?",
              "You are responsible for this: \"{r}\". Half the information you need is missing. How do you proceed?",
              "Two deadlines clash while you are working on this: \"{r}\". How do you decide, and whom do you tell?")
    for frame, duty in zip(frames, job.responsibilities, strict=False):
        questions.append(_question(
            "scenario", difficulty, frame.format(r=duty.rstrip(".")), f"Job responsibility: {duty}",
            ["Asks clarifying questions", "Breaks the work into steps", "Considers risks and the people affected"],
            "There is no single right answer. Look for sensible questions, order of steps and communication."))
    return questions


def _behavioral(data: ResumeData, job: JobProfile) -> list[dict]:
    wanted = [s for s in (*job.required_skills, *job.preferred_skills) if s in _BEHAVIORAL]
    shown = [s.name for s in data.skills if s.kind == "soft" and s.name in _BEHAVIORAL]
    picks = list(dict.fromkeys([*wanted, *shown, "Problem Solving", "Teamwork", "Adaptability"]))[:4]
    result = []
    for name in picks:
        source = "Job asks for" if name in wanted else "Resume mentions" if name in shown else "Useful in any role:"
        result.append(_question(
            "behavioral", "intermediate", _BEHAVIORAL[name], f"{source} {name.lower()}", _STAR,
            "Listen for situation, task, action and result. Ask follow-up questions if one is missing."))
    return result


def built_in_questions(data: ResumeData, job: JobProfile, match: MatchResult) -> list[dict]:
    difficulty = "advanced" if job.min_years >= 5 else "intermediate" if job.min_years >= 2 else "foundation"
    hr = [_question("hr", "foundation", q.format(title=job.title), based, criteria, guidance)
          for q, criteria, guidance, based in _HR]


    return [*_technical(match, difficulty), *_projects(data), *_scenarios(job, difficulty),
            *_behavioral(data, job), *hr]


def generate_questions(data: ResumeData, job: JobProfile, match: MatchResult,
                       categories: list[str]) -> tuple[list[dict], str, str | None]:
    """(questions, engine, notice)"""
    questions = [q for q in built_in_questions(data, job, match) if q["category"] in categories]
    outcome = try_llm(
        "interview questions",
        "Write 3 to 5 interview questions for each of these categories: " + ", ".join(categories) + ". "
        "Base each on a specific fact from the resume or the job and quote it in based_on. Give 3 or 4 "
        "evaluation criteria and one or two sentences on what a good answer covers. difficulty is "
        "foundation, intermediate or advanced. Never ask about protected characteristics, family, health, "
        "age or origin, and do not judge personality.",
        {"job": {"title": job.title, "description": job.description,
                 "responsibilities": job.responsibilities, "required_skills": job.required_skills},
         "resume": redact(source_text(data), data.full_name),
         "missing_required_skills": [m["name"] for m in match.missing_required]},
        _LLMQuestions,
    )
    if outcome.value:
        # A question may explore new ground, but the fact it is based on has to exist.
        facts = "\n".join([source_text(data), job.title, job.description, *job.responsibilities, *job.required_skills])
        usable = [q.model_dump() for q in outcome.value.questions
                  if q.category in categories and not invented_claims(q.based_on, facts)]
        for question in usable:
            if question["difficulty"] not in ("foundation", "intermediate", "advanced"):
                question["difficulty"] = "intermediate"
        if usable:
            return usable, outcome.engine, None
        return questions, BUILT_IN, "The AI questions were not based on the resume or the job, so the built-in engine wrote these."
    return questions, BUILT_IN, outcome.notice
