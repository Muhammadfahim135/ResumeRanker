"""Degrees, levels and fields of study."""

import re

from app.models.enums import EDUCATION_RANK

_WORDS = {
    "doctorate": r"ph\.?\s?d\b|doctorate|doctoral|doctor of|d\.?phil",
    "master": r"master(?:'?s)?\b|\bm\.?\s?sc\b|\bmba\b|\bm\.?\s?tech\b|\bm\.?\s?eng\b|\bm\.?phil\b"
              r"|\bm\.?\s?com\b|\bm\.?ed\b",
    "bachelor": r"bachelor(?:'?s)?\b|\bb\.?\s?sc\b|\bbba\b|\bb\.?\s?tech\b|\bb\.?\s?eng\b"
                r"|\bb\.?\s?com\b|\bbscs\b|\bbsse\b|\bbsit\b|\bllb\b|\bmbbs\b|\bb\.?ed\b|\bbfa\b"
                r"|undergraduate degree",
    "diploma": r"(?<!high school )(?<!secondary school )diploma|associate(?:'?s)? degree|associate (?:of|in)|\bhnd\b|foundation degree",
    "high_school": r"high school|secondary school|matriculation|\bmatric\b|intermediate\b"
                   r"|a-levels?|\bgcses?\b|\bged\b|\bhssc\b|\bssc\b",
}
# Two-letter abbreviations are only degrees in capitals ("BE", not "be"), and "Boston, MA" is a
# place.
_ABBREVIATIONS = {
    "master": r"\bM\.?S\.?(?:CS)?(?![\w'])|\bM\.A\.|(?<!, )\bMA\b(?!')|\bM\.E\.?|\bMCA\b|\bMSN\b",
    "bachelor": r"\bB\.?S\.?(?:CS|SE|IT|N)?(?![\w'])|\bB\.?A\.?(?![\w'])|\bB\.?E\.?(?![\w'])|\bBCA\b",
    "diploma": r"\bA\.?A\.?S?\.?(?![\w'])|\bA\.S\.?",
}
INSTITUTION = re.compile(
    r"(?i:universit|college|institut|school|academy|polytechnic|\buniv\b)"
    r"|\b(?:MIT|IIT|NIT|BITS|NUST|FAST|LUMS|GIKI|COMSATS|UCLA|UCL|LSE|NYU|ETH|EPFL|CUNY|SUNY|Caltech)\b"
    r"|\bUC [A-Z][a-z]+|\b(?:Georgia|Virginia|Texas) Tech\b"
)
_CREDENTIAL = re.compile(r"diploma|certificate|degree", re.IGNORECASE)
# Abbreviations that already name the subject.
_FIELD_IN_DEGREE = [
    (re.compile(r"\b[BM]\.?S\.?\s?CS\b"), "Computer Science"), (re.compile(r"\b[BM]\.?S\.?\s?SE\b"), "Software Engineering"),
    (re.compile(r"\b[BM]\.?S\.?\s?IT\b"), "Information Technology"), (re.compile(r"\b[BM]CA\b"), "Computer Applications"),
    (re.compile(r"\b[BM]\.?B\.?A\b"), "Business Administration"), (re.compile(r"\b[BM]\.?\s?Com\b", re.I), "Commerce"),
    (re.compile(r"\bLL\.?[BM]\b"), "Law"), (re.compile(r"\bMBBS\b"), "Medicine"), (re.compile(r"\b(?:BSN|MSN)\b"), "Nursing"),
]

# Families of related subjects; a job asking for one accepts the others as "related".
FIELD_GROUPS: list[tuple[str, ...]] = [
    ("computer science", "software engineering", "information technology", "computer engineering",
     "computing", "information systems", "informatics", "computer applications",
     "artificial intelligence", "data science", "cybersecurity", "cyber security"),
    ("data science", "statistics", "mathematics", "applied mathematics", "analytics",
     "artificial intelligence", "computer science", "economics", "actuarial science"),
    ("electrical engineering", "electronics", "electronic engineering", "computer engineering",
     "telecommunications", "mechatronics"),
    ("mechanical engineering", "industrial engineering", "manufacturing engineering",
     "mechatronics", "aerospace engineering"),
    ("civil engineering", "structural engineering", "architecture", "construction management"),
    ("business administration", "business", "management", "commerce", "economics",
     "business management", "international business"),
    ("accounting", "finance", "commerce", "economics", "business administration",
     "accounting and finance", "banking"),
    ("marketing", "communications", "business administration", "media studies", "journalism",
     "advertising", "mass communication", "public relations"),
    ("human resources", "human resource management", "psychology", "business administration",
     "organizational behavior", "industrial relations"),
    ("graphic design", "visual communication", "fine arts", "interaction design", "design",
     "human-computer interaction", "multimedia"),
    ("nursing", "medicine", "public health", "health sciences", "biology", "pharmacy"),
    ("english", "english literature", "journalism", "linguistics", "communications", "literature"),
    ("education", "teaching", "child development", "psychology"),
    ("supply chain management", "logistics", "operations management", "industrial engineering",
     "business administration"),
]


def degree_in(line: str) -> tuple[str, re.Match[str]] | None:
    """(level, match) of the highest degree named in a line."""
    best = None
    for level, pattern in _WORDS.items():
        match = re.search(pattern, line, re.IGNORECASE)
        if match and (best is None or EDUCATION_RANK[level] > EDUCATION_RANK[best[0]]):
            best = (level, match)
    for level, pattern in _ABBREVIATIONS.items():
        match = re.search(pattern, line)
        if match and (best is None or EDUCATION_RANK[level] > EDUCATION_RANK[best[0]]):
            best = (level, match)
    return best


def field_in_abbreviation(degree: str) -> str | None:
    """"BSCS" is a degree in computer science, even though no field is written out."""
    return next((field for pattern, field in _FIELD_IN_DEGREE if pattern.search(degree)), None)


def names_institution(text: str) -> bool:
    """"High School Diploma" is what someone earned; "Lincoln High School" is where."""
    return bool(INSTITUTION.search(text)) and not (degree_in(text) and _CREDENTIAL.search(text))


def highest_level(levels: list[str]) -> str:
    return max(levels, key=EDUCATION_RANK.__getitem__, default="none")


def _norm(field: str) -> str:
    field = re.sub(r"[^a-z\s-]", " ", field.lower())
    return re.sub(r"\s+", " ", field).strip()


def field_match(candidate_field: str | None, wanted: list[str]) -> tuple[str, str | None]:
    """("exact" | "related" | "different" | "unknown", the wanted field it met)"""
    if not candidate_field:
        return "unknown", None
    have = _norm(candidate_field)
    for want in wanted:
        target = _norm(want)
        if target and (target in have or have in target):
            return "exact", want
    for want in wanted:
        target = _norm(want)
        for group in FIELD_GROUPS:
            if any(g in target for g in group) and any(g in have for g in group):
                return "related", want
    return "different", None
