"""Reads a pasted job advert: title, criteria, skills and statements a resume can be compared with.

Everything found is a suggestion for the recruiter to check. What the advert does not say stays
empty.
"""

import re
from dataclasses import dataclass, field

from app.nlp import education
from app.nlp.extraction import clean_text
from app.nlp.parser import TITLE
from app.nlp.skills import match_line

OPTIONAL = re.compile(r"\b(?:plus|bonus|nice[- ]to[- ]haves?|good to have|preferred|preferably|ideally|desirable|"
                      r"desired|optional|(?<!take )(?<!taking )advantage(?:ous)?|beneficial)\b", re.IGNORECASE)
_HEADINGS = [
    ("preferred", r"nice[- ]to[- ]haves?|good to have|preferred.*|bonus.*|desirable.*|desired.*|(?:a |big )?plus(?:es)?"),
    ("duties", r"(?:key |main |your |job |core )?(?:responsibilities|duties|tasks|accountabilities)(?: include)?|"
               r"what you(?:'ll| will)? (?:do|be doing|work on)|your role|in this role.*|day[- ]to[- ]day.*"),
    ("needs", r"(?:minimum |basic |required |key |job |our )?(?:requirements|qualifications|criteria)|must[- ]haves?|"
              r"(?:required |essential |key |technical )?skills(?: (?:and|&) (?:experience|qualifications))?|"
              r"what (?:you(?:'ll| will)? (?:need|bring|have)|we(?:'re| are) looking for|we need)|who you are|about you|"
              r"your (?:profile|skills|background)|(?:education|experience)(?: (?:and|&) (?:education|experience))?"),
    ("other", r"(?:our |the )?benefits.*|perks.*|what we offer|we offer|why (?:join|work).*|about (?:us|the company|.* inc)|"
              r"who we are|our company|company (?:overview|description)|how to apply|to apply|salary.*|compensation.*|"
              r"equal opportunit.*|diversity.*|our (?:values|culture|mission)"),
    ("intro", r"(?:job |role |position )?(?:description|summary|overview|purpose)|about (?:the|this) (?:job|role|position)|the role"),
]
_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
_COUNT = rf"(\d{{1,2}}|{'|'.join(list(_NUMBERS)[1:])})"
_YEARS = re.compile(rf"\b{_COUNT}\s*(?:\(\d+\)\s*)?\+?\s*(?:(?:-|to|or)\s*{_COUNT}\s*)?\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)
_ABOUT_EMPLOYER = re.compile(r"\b(?:we|we've|our|us|company|combined|founded|history|in business|ago|old|of age|contract)\b", re.I)
_ABOUT_WORK = re.compile(r"\b(?:experience|working|background|hands[- ]on|similar role|in the field|professional)\b", re.I)
_DEGREES = [  # lowest first: "Bachelor's or Master's" asks for a Bachelor's
    ("high_school", r"(?i:high school|secondary school)|\bGED\b"),
    ("diploma", r"(?i:associate(?:'?s)? degree|(?<!high school )\bdiploma\b)|\bHND\b"),
    ("bachelor", r"(?i:\bbachelor|\b(?:undergraduate|university|college|relevant|related) degree|\bdegree in\b)"
                 r"|\b(?:B\.?Sc|BS|BA|B\.?Tech)\b|\bB\.S\."),
    ("master", r"(?i:\bmaster(?:'?s\b| of\b| degree))|\b(?:M\.?Sc|MBA)\b"),
    ("doctorate", r"(?i:\bPh\.?\s?D\b|\bdoctorate\b)"),
]
_EMPLOYMENT = [("internship", r"\binternship\b"), ("part_time", r"\bpart[- ]time\b"), ("temporary", r"\btemporary\b"),
               ("contract", r"\b(?:fixed[- ]term|contract (?:role|position|job)|contractor)\b"), ("full_time", r"\bfull[- ]time\b")]
# Lines that only state something already read into a field of its own.
_FACT = re.compile(r"(?i)\W*(?:(?:job title|position|role|title|vacancy|(?:job )?location)\s*[:\-]|"
                   r"(?:(?:employment|job) type\s*:\s*)?(?:full|part)[- ]time\W*$)")


@dataclass
class Advert:
    title: str | None = None
    location: str | None = None
    employment_type: str | None = None
    min_years: float = 0
    max_years: float | None = None
    education_level: str = "none"
    education_fields: list[str] = field(default_factory=list)
    description: str = ""
    responsibilities: list[str] = field(default_factory=list)
    qualifications: list[str] = field(default_factory=list)
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)


def _heading(line: str) -> str | None:
    text = re.sub(r"^[\W\d_]+|[\W_]+$", "", line).lower()
    if not text or len(text.split()) > 7:
        return None
    known = next((kind for kind, pattern in _HEADINGS if re.fullmatch(pattern, text)), None)
    # Unknown short lines ending in a colon start something new that is not a list of duties.
    return known or ("intro" if line.rstrip().endswith(":") and not match_line(line, in_skill_section=False) else None)


def _sections(text: str) -> list[tuple[str, str]]:
    """(kind, line) for every line that is not a heading."""
    kind, result = "intro", []
    for line in text.split("\n"):
        if not line.strip():
            continue
        if heading := _heading(line):
            kind = heading
            continue
        name, colon, rest = line.partition(":")
        if colon and rest.strip() and (inline := _heading(name)):  # "Requirements: Python, SQL"
            result.append((inline, rest.strip()))
            continue
        result.append((kind, line.strip()))
    return result


def advert_skills(text: str) -> tuple[list[str], list[str]]:
    """Required and preferred skills. "GraphQL is a plus" and everything under a heading such as
    "Nice to have" are preferred. What the company says about itself is not a requirement."""
    required, preferred = {}, {}
    for kind, line in _sections(clean_text(text)):
        if kind == "other":
            continue
        for sentence in re.split(r"(?<=[.;!?])\s+", line):
            names = dict.fromkeys(name for name, _ in match_line(sentence, in_skill_section=False))
            (preferred if kind == "preferred" or OPTIONAL.search(sentence) else required).update(names)
    return list(required), [name for name in preferred if name not in required]


def _years(sentences: list[str]) -> tuple[float, float | None]:
    """The largest minimum asked for: "5+ years as a developer, 2+ years of Python" is five."""
    best: tuple[float, float | None] = (0, None)
    for sentence in sentences:
        if _ABOUT_EMPLOYER.search(sentence) or not _ABOUT_WORK.search(sentence):
            continue
        for match in _YEARS.finditer(sentence):
            low, high = (int(_NUMBERS.get(n.lower(), n)) if n else None for n in match.groups())
            if best[0] < low <= 20:
                best = (low, high if high and high >= low else None)
    return best


def _education(sentences: list[str]) -> tuple[str, list[str]]:
    """The lowest degree in the first sentence that names one, and the subjects in that sentence."""
    subjects = sorted({name for group in education.FIELD_GROUPS for name in group}, key=len, reverse=True)
    subject = re.compile(rf"\b(?:{'|'.join(map(re.escape, subjects))})\b", re.IGNORECASE)
    for sentence in sentences:
        level = next((name for name, pattern in _DEGREES if re.search(pattern, sentence)), None)
        if level:
            return level, list(dict.fromkeys(m.group(0).title() for m in subject.finditer(sentence)))[:10]
    return "none", []


def read_advert(text: str) -> Advert:
    text = clean_text(text)
    parts = _sections(text)
    advert = Advert()
    label = re.search(r"(?im)^\s*(?:job title|position|role|title|vacancy)\s*[:\-]\s*(.{2,100})$", text)
    first = next((line for line in text.split("\n") if line.strip()), "").strip("• ")
    if label:
        advert.title = label.group(1).strip(" .")
    elif len(first.split()) <= 9 and not first.endswith((".", ":")):
        # "Senior Data Engineer - Berlin (m/f/d)" -> the part that names the job
        pieces = [p.strip() for p in re.split(r"\s+[-|]\s+|\t|\s{2,}|\s*\(", first)]
        advert.title = next((p for p in pieces if TITLE.search(p)), None)
    if place := re.search(r"(?im)^\W*(?:job )?location\s*[:\-]\s*(.{2,100})$", text):
        # "Gothenburg, full-time" or "Leeds (permanent)": the rest of the line says how, not where.
        where = re.split(r"(?i)(?:^|[\s,;|/(\-]+)(?:(?:full|part)[- ]time|permanent|contract|temporary|internship)\b", place.group(1))[0]
        advert.location = where.strip(" .,;|") or None
    advert.employment_type = next((kind for kind, pattern in _EMPLOYMENT if re.search(pattern, text, re.I)), None)

    def lines(kind: str) -> list[str]:
        found = (line.strip("• ").strip()[:600] for k, line in parts if k == kind)
        return list(dict.fromkeys(line for line in found if line))[:40]

    firm = [s for kind, line in parts if kind in ("needs", "intro", "duties")
            for s in re.split(r"(?<=[.;!?])\s+", line) if not OPTIONAL.search(s)]
    advert.min_years, advert.max_years = _years(firm)
    advert.education_level, advert.education_fields = _education(firm)
    advert.required_skills, advert.preferred_skills = advert_skills(text)
    advert.responsibilities, advert.qualifications = lines("duties"), lines("needs")
    intro = [line.strip("• ") for kind, line in parts if kind == "intro" and not _FACT.match(line)]
    if advert.title and intro and advert.title in intro[0] and len(intro[0].split()) <= 9:
        intro = intro[1:]
    extras = lines("preferred")
    advert.description = "\n".join([*intro, *(["Nice to have:", *extras] if extras else [])]).strip()
    if len(advert.description) < 20:
        advert.description = text[:20000]
    return advert
