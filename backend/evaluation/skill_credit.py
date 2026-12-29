"""Shows how LISTED_SKILL_CREDIT was chosen.

    python -m evaluation.skill_credit

A skill that is only listed earns this share of the points of a skill shown in a role or project. The
value is chosen on the first group of jobs and checked on the second, which took no part in the choice.
"""

import numpy as np

from app.nlp import matching
from app.nlp.extraction import clean_text
from app.nlp.matching import DEFAULT_WEIGHTS, JobMatcher, build_resume_profile
from app.nlp.parser import parse_resume
from evaluation.dataset import JOBS, RESUMES, as_text, grade
from evaluation.ranking import TODAY, combine, measure, signal_scores

CHOOSE = ("java", "nurse", "android", "recruiter", "ux")
CHECK = tuple(name for name in JOBS if name not in CHOOSE)


def main() -> None:
    scores, _ = signal_scores()
    profiles = [build_resume_profile(parse_resume(clean_text(as_text(s, i % 3)))) for i, s in enumerate(RESUMES)]
    matchers = [JobMatcher(job, today=TODAY) for job in JOBS.values()]
    grades = np.array([[grade(s, job) for s in RESUMES] for job in JOBS])
    names = list(JOBS)
    used = matching.LISTED_SKILL_CREDIT
    print("| Credit | nDCG@6, chosen on | MAP | Pairs | nDCG@6, checked on | MAP | Pairs |\n" + "|---" * 7 + "|")
    for credit in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4):
        matching.LISTED_SKILL_CREDIT = credit
        skills = np.array([[m._skills(p)[0] for p in profiles] for m in matchers], dtype=float)
        result = measure(combine({**scores, "signal:skills": skills}, DEFAULT_WEIGHTS), grades)
        cells = [f"{result[k][[names.index(n) for n in group]].mean():.3f}" for group in (CHOOSE, CHECK)
                 for k in ("ndcg", "map", "pairs")]
        print(f"| {credit}{' (used)' if credit == used else ''} | " + " | ".join(cells) + " |")
    matching.LISTED_SKILL_CREDIT = used


if __name__ == "__main__":
    main()
