"""Measures how often the parser reads each field correctly.

    python -m evaluation.parsing            print the table
    python -m evaluation.parsing --errors   also list every difference

Three sets with known contents are used:

    new layouts     the 60 resumes of `evaluation.dataset` in three layouts the parser was not
                    corrected on. This is the figure to quote.
    first layouts   the same resumes in the three layouts whose mistakes were corrected
    sample files    13 PDF and Word files, including a two-column page and a scan. The parser was
                    developed with them

Skills are compared with what the skills line of a resume lists. Extra skills found in the text of a
job are not counted as mistakes, because they are often right.
"""

import sys
from collections import defaultdict
from pathlib import Path

from app.nlp.dates import find_range
from app.nlp.education import degree_in
from app.nlp.extraction import clean_text, extract
from app.nlp.parser import parse_resume
from app.nlp.schema import ResumeData
from app.nlp.skills import normalise_skill, taxonomy
from evaluation.dataset import RESUMES, as_text, as_text_unseen
from scripts.sample_people import PEOPLE

FILES = Path(__file__).resolve().parents[2] / "sample_data" / "resumes"


def _known_skills(line: str) -> set[str]:
    """Skills the taxonomy knows. The others cannot be recognised by design and are counted apart."""
    return {name for name in (normalise_skill(s) for s in line.split(", ")) if name in taxonomy()}


def written_out(layout, *, years_only: int | None = None) -> list[tuple[str, ResumeData, dict]]:
    """The labelled resumes in a layout. `years_only` is the style that shows no months."""
    cases = []
    for i, sample in enumerate(RESUMES):
        level, _, school, year = sample.degree
        text, short = layout(sample, i % 3), i % 3 == years_only
        expected = {
            "name": sample.name, "headline": sample.headline, "summary": sample.summary,
            "roles": [(title, company, start[:4] if short else start, (end[:4] if short else end) or None)
                      for title, company, start, end, _ in sample.roles],
            "bullets": [len(bullets) for *_, bullets in sample.roles],
            "degree level": level, "institution": school, "graduation year": year, "skills": _known_skills(sample.skills)}
        cases.append((f"{sample.name} (layout {i % 3})", parse_resume(clean_text(text)), expected))
    return cases


def sample_files() -> list[tuple[str, ResumeData, dict]]:
    cases = []
    for person in PEOPLE:
        if not (FILES / person["file"]).exists():
            continue
        roles = []
        for title, company, period, _ in person["experience"]:
            found = find_range(period)
            roles.append((title, company, found and found[0], found and found[1]))
        expected = {"name": person["name"], "headline": person["title"], "summary": person["summary"], "roles": roles,
                    "bullets": [len(bullets) for *_, bullets in person["experience"]],
                    "skills": _known_skills(person["skills"])}
        if person["education"]:
            degree, school, year = person["education"][0]
            expected |= {"degree level": (degree_in(degree) or ("none",))[0], "institution": school, "graduation year": year}
        cases.append((person["file"], parse_resume(extract((FILES / person["file"]).read_bytes()).text), expected))
    return cases


def compare(cases) -> tuple[dict[str, list[int]], list[str]]:
    """field -> [correct, total], and a list of the differences."""
    counts, errors = defaultdict(lambda: [0, 0]), []

    def check(who: str, name: str, found, wanted) -> None:
        same = str(found or "").casefold() == str(wanted or "").casefold()
        counts[name][0] += same
        counts[name][1] += 1
        if not same:
            errors.append(f"{who}: {name} is {found!r}, expected {wanted!r}")

    for who, data, wanted in cases:
        school = data.education[0] if data.education else None
        for name, found in (("name", data.full_name), ("headline", data.headline), ("summary", data.summary)):
            check(who, name, found, wanted[name])
        check(who, "number of jobs", len(data.experience), len(wanted["roles"]))
        for i, (title, company, start, end) in enumerate(wanted["roles"]):
            role = data.experience[i] if i < len(data.experience) else None
            check(who, "job title", role and role.title, title)
            check(who, "employer", role and role.company, company)
            check(who, "job dates", role and (role.start, role.end), (start, end))
            check(who, "bullets per job", role and len(role.highlights), wanted["bullets"][i])
        if "institution" in wanted:
            check(who, "degree level", school and school.level, wanted["degree level"])
            check(who, "institution", school and school.institution, wanted["institution"])
            check(who, "graduation year", school and school.year, wanted["graduation year"])
        missed = wanted["skills"] - {s.name for s in data.skills}
        counts["listed skills"][0] += len(wanted["skills"]) - len(missed)
        counts["listed skills"][1] += len(wanted["skills"])
        if missed:
            errors.append(f"{who}: skills not found: {sorted(missed)}")
    return counts, errors


def main() -> None:
    sets = {"New layouts": compare(written_out(as_text_unseen, years_only=2)),
            "First layouts": compare(written_out(as_text)), "Sample files": compare(sample_files())}
    print("| Field | " + " | ".join(sets) + " |\n|---|" + "---|" * len(sets))
    for name in next(iter(sets.values()))[0]:
        cells = [f"{100 * good / total:.0f}% ({good}/{total})" for good, total in (counts[name] for counts, _ in sets.values())]
        print(f"| {name.capitalize()} | " + " | ".join(cells) + " |")
    if "--errors" in sys.argv:
        for title, (_, errors) in sets.items():
            print(f"\n{title}")
            print("\n".join(f"  {e}" for e in errors))


if __name__ == "__main__":
    main()
