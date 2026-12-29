"""Rule-based resume parser with a confidence and a reason for every field.

Personal characteristics (birth date, gender, marital status, nationality, religion, photo) are
deliberately not extracted.
"""

import re

from pydantic import ValidationError

from app.core.text import counted
from app.nlp import dates, education
from app.nlp.resources import spacy_model
from app.nlp.schema import (
    CertificationItem,
    EducationItem,
    ExperienceItem,
    FieldConfidence,
    LanguageItem,
    ProjectItem,
    ResumeData,
    SkillItem,
)
from app.nlp.sections import heading_of, split_sections
from app.nlp.skills import extract_skills, match_line

EMAIL = re.compile(r"[A-Za-z0-9][\w.+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\w/.-])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{1,5}\)[\s.-]?)?\d{2,5}(?:[\s.-]?\d{2,5}){1,4}(?![\w/])")
LINK = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in|github\.com|gitlab\.com|behance\.net|"
    r"dribbble\.com|medium\.com|kaggle\.com/?)[\w\-./@]*|https?://[^\s|,;)]+",
    re.IGNORECASE,
)
TITLE = re.compile(
    r"\b(?:engineer|developer|manager|analyst|designer|intern|internee|consultant|lead|director|"
    r"specialist|coordinator|administrator|architect|scientist|officer|assistant|associate|nurse|"
    r"teacher|accountant|executive|representative|technician|supervisor|recruiter|writer|editor|"
    r"trainer|lecturer|professor|researcher|head|president|founder|co-founder|cto|ceo|cfo|cashier|"
    r"clerk|agent|advisor|adviser|tester|programmer|strategist|planner|buyer|auditor|trainee|"
    r"freelancer|instructor|tutor|marketer|owner|partner|operator|driver|chef|controller|"
    r"bookkeeper|receptionist|secretary|generalist|practitioner|therapist|pharmacist|sysadmin|"
    r"devops|qa|sre|copywriter|producer|photographer|animator|paralegal|attorney|lawyer|"
    r"volunteer|fellow|ambassador|apprentice|contractor|evangelist|counselor|librarian|"
    r"doctor|physician|surgeon|dentist|paramedic|midwife|carer|caregiver|psychologist|biologist|chemist|"
    r"physicist|statistician|economist|actuary|\w*therapist|worker|operative|guard|inspector|surveyor|"
    r"investigator|electrician|mechanic|plumber|carpenter|welder|machinist|fitter|installer|picker|packer|"
    r"dispatcher|foreman|superintendent|cleaner|housekeeper|gardener|cook|baker|waiter|waitress|barista|"
    r"bartender|host|concierge|steward|pilot|stylist|artist|illustrator|musician|journalist|translator|"
    r"interpreter|coach|headhunter|broker|trader|banker|underwriter|merchandiser|salesperson|seller|expert)s?\b",
    re.IGNORECASE,
)
_COMPANY_HINT = re.compile(
    r"\b(?:inc|llc|ltd|limited|corp|corporation|gmbh|plc|pvt|company|group|solutions|"
    r"technologies|systems|labs|studio|agency|bank|hospital|university|college|school|services|"
    r"consulting|partners|holdings|foundation|clinic|industries|software|networks)\b\.?",
    re.IGNORECASE,
)
_LOCATION = re.compile(r"^[A-Z][\w.'-]+(?: [A-Z][\w.'-]+){0,3},\s*[A-Z][\w.' -]{1,30}$|^Remote$")
_STATED_YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:years|yrs)\b(?:\s+\w+){0,4}?\s+experience", re.I)
_LANGUAGES = """english spanish french german italian portuguese dutch russian polish ukrainian
czech slovak hungarian romanian bulgarian greek turkish arabic hebrew persian farsi urdu hindi
bengali punjabi pashto sindhi balochi gujarati marathi tamil telugu kannada malayalam sinhala
nepali chinese mandarin cantonese japanese korean vietnamese thai indonesian malay tagalog
filipino swahili amharic hausa yoruba igbo zulu xhosa somali kurdish azerbaijani kazakh uzbek
armenian georgian burmese khmer lao mongolian welsh irish basque galician maltese afrikaans swedish norwegian danish finnish icelandic
estonian latvian lithuanian croatian serbian slovenian albanian catalan""".split()
_LANGUAGE = re.compile(rf"\b({'|'.join(_LANGUAGES)})\b", re.IGNORECASE)
_LEVEL = re.compile(
    r"\b(native|mother tongue|bilingual|fluent|full professional|professional working|"
    r"professional|proficient|advanced|upper intermediate|intermediate|conversational|working|"
    r"basic|elementary|beginner|limited|[ABC][12])\b",
    re.IGNORECASE,
)
_PARTS = re.compile(r"\t+|\s{2,}|\s*[|•@·]\s*|\s+-\s+|\s+at\s+(?=[A-Z])")

REQUIRED_FIELDS = ("full_name", "email", "phone", "summary", "skills", "experience", "education")


def parse_resume(text: str) -> ResumeData:
    sections = split_sections(text)
    header = sections.get("header", "")
    data = ResumeData(sections_found=[s for s in sections if s != "header"])
    confidence: dict[str, FieldConfidence] = {}

    def record(field: str, value, score: float, reason: str) -> None:
        if not value:
            return
        try:
            setattr(data, field, value)
        except ValidationError:  # one unusable field is reported as missing; the rest is kept
            return
        confidence[field] = FieldConfidence(score=round(score, 2), reason=reason)

    contact_text = "\n".join((header, sections.get("contact", ""), sections.get("personal", "")))
    email, where = _first(EMAIL, contact_text, text)
    record("email", email and email.lower(), 0.98 if where == "header" else 0.85,
           f"Email address found in the {where}")
    phone, where = _find_phone(contact_text, text)
    record("phone", phone, 0.92 if where == "header" else 0.7, f"Phone number found in the {where}")
    data.links = _links(text)

    name, score, reason = _find_name(text, header, data.email)
    record("full_name", name, score, reason)
    location = _find_location(contact_text)
    record("location", location, 0.75, "City and region pattern near the contact details")

    summary = _paragraph(sections.get("summary", ""))
    if summary:
        record("summary", summary, 0.95, "Text under a summary heading")
    else:
        prose = [ln for ln in header.split("\n") if len(ln) > 80 and not EMAIL.search(ln)]
        record("summary", _paragraph("\n".join(prose)), 0.6, "Prose above the first heading")

    experience = _parse_experience(sections.get("experience", ""))
    if experience:
        dated = sum(bool(e.start) for e in experience)
        titled = sum(bool(e.title) for e in experience)
        record("experience", experience, 0.45 + 0.3 * dated / len(experience)
               + 0.2 * titled / len(experience),
               f"{counted(len(experience), 'role')} found; {dated} with dates, {titled} with a title")

    schools = _parse_education(sections.get("education", ""))
    if schools:
        leveled = sum(e.level != "none" for e in schools)
        record("education", schools, 0.5 + 0.45 * leveled / len(schools),
               f"{len(schools)} entr{'y' if len(schools) == 1 else 'ies'}; {leveled} with a recognised degree")

    found = extract_skills(_skill_sections(sections, experience))
    if found:
        average = sum(s.confidence for s in found) / len(found)
        record("skills", [SkillItem(**vars(s)) for s in found], average,
               f"{len(found)} skills recognised"
               + ("" if "skills" in sections else "; there is no separate skills section"))

    record("certifications", _parse_certifications(sections.get("certifications", "")), 0.85,
           "Entries under a certifications heading")
    record("projects", _parse_projects(sections.get("projects", "")), 0.8,
           "Entries under a projects heading")
    languages, where = _parse_languages(sections)
    record("languages", languages, 0.9 if where == "languages" else 0.65,
           "Entries under a languages heading" if where == "languages" else "Mentioned with a level")

    headline = _find_headline(header, data)
    record("headline", headline, 0.8 if headline and headline in header else 0.65,
           "Title line near the name" if headline and headline in header else "Most recent job title")

    data.confidence = confidence
    data.missing = missing_fields(data)
    return data


def _skill_sections(sections: dict[str, str], experience: list[ExperienceItem]) -> dict[str, str]:
    """Employer names are not evidence of a skill ("Harbor Logistics LLC"), so skills are looked
    for in job titles and descriptions only."""
    if not experience:
        return sections
    lines = [line for role in experience for line in (role.title or "", *role.highlights) if line]
    return {**sections, "experience": "\n".join(lines)}


def missing_fields(data: ResumeData) -> list[str]:
    return [name for name in REQUIRED_FIELDS if not getattr(data, name)]


def stated_years(text: str) -> int | None:
    """"7+ years of experience" as claimed in prose; only used when no role has dates."""
    match = _STATED_YEARS.search(text)
    return int(match.group(1)) if match and int(match.group(1)) <= 50 else None


# --- Contact details ---------------------------------------------------------------------------


def _first(pattern: re.Pattern[str], header: str, text: str) -> tuple[str | None, str]:
    for source, where in ((header, "header"), (text, "body")):
        match = pattern.search(source)
        if match:
            return match.group(0), where
    return None, "body"


def _find_phone(header: str, text: str) -> tuple[str | None, str]:
    for source, where in ((header, "header"), (text, "body")):
        for match in PHONE.finditer(EMAIL.sub(" ", LINK.sub(" ", source))):
            value = match.group(0).strip(" .-")
            digits = re.sub(r"\D", "", value)
            looks_like_years = re.fullmatch(r"(?:19|20)\d\d\s*[-. ]\s*(?:19|20)\d\d", value)
            if 9 <= len(digits) <= 15 and not looks_like_years:
                return value, where
    return None, "body"


def _links(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for match in LINK.finditer(text):
        seen.setdefault(match.group(0).rstrip("./)"), None)
    return [link for link in seen if len(link) <= 300][:10]


def _name_like(line: str) -> bool:
    words = line.split()
    if not 2 <= len(words) <= 5 or len(line) > 48:
        return False
    if any(c.isdigit() for c in line) or re.search(r"[@/:|,]", line.rstrip(",")):
        return False
    if heading_of(line) or TITLE.search(line) or _COMPANY_HINT.search(line):
        return False
    if re.search(r"\b(?:resume|curriculum|vitae|cv|street|road|avenue)\b", line, re.I):
        return False
    if match_line(line, in_skill_section=False):
        return False
    return all(re.fullmatch(r"[^\W\d_][\w.'-]*", w) for w in words) and all(
        w[0].isupper() or w.lower() in ("de", "van", "der", "bin", "al", "el", "da", "von", "ul")
        for w in words
    )


def _tidy_name(name: str) -> str:
    name = _COURTESY.sub("", re.sub(r"\s+", " ", name)).strip(" ,.")
    if name.isupper() or name.islower():
        name = re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), name.lower())
    return name


# Forms of address are not part of the name, and some would reveal gender or marital status.
_COURTESY = re.compile(r"^(?:dr|mr|mrs|ms|miss|mx|prof|professor|engr)\.?\s+(?=\S)", re.IGNORECASE)


def _find_name(text: str, header: str, email: str | None) -> tuple[str | None, float, str]:
    label = re.search(r"(?im)^\s*(?:full\s+)?name\s*[:\-]\s*(.+)$", text)
    if label and _name_like(label.group(1).split("  ")[0].strip()):
        return _tidy_name(label.group(1).split("  ")[0]), 0.95, "Labelled as the name"

    top = [ln for ln in (header or text).split("\n") if ln.strip()][:10]
    candidates = [p.strip() for ln in top for p in re.split(r"\t+|\s{2,}|\s*[|•]\s*|\s+-\s+", ln)]
    candidates = [re.sub(r",?\s*\(?(?:PhD|MBA|PMP|CPA|RN|MSc|BSc|MD|P\.?Eng)\)?\.?$", "", c).strip()
                  for c in candidates]
    named = [c for c in candidates if _name_like(_COURTESY.sub("", c))]
    local = re.sub(r"[^a-z]", "", (email or "").split("@")[0].lower())
    people = {ent.text.strip().lower() for ent in spacy_model()("\n".join(top)[:600]).ents
              if ent.label_ == "PERSON"}
    for name in named:
        parts = [re.sub(r"[^a-z]", "", w.lower()) for w in name.split()]
        if local and any(len(p) >= 3 and p in local for p in parts):
            return _tidy_name(name), 0.96, "Near the top and matches the email address"
    for name in named:
        if any(name.lower() in p or p in name.lower() for p in people):
            return _tidy_name(name), 0.88, "Near the top and recognised as a person's name"
    if named:
        return _tidy_name(named[0]), 0.7, "First name-like line of the document"
    # Some people use one name. The email address has to confirm it.
    for word in candidates[:2]:
        if re.fullmatch(r"[^\W\d_]{3,}", word) and word[0].isupper() and re.sub(r"[^a-z]", "", word.lower()) in (
                local, *re.split(r"[^a-z]+", (email or "").split("@")[0].lower())) and not heading_of(word):
            return _tidy_name(word), 0.75, "A single name that matches the email address"
    return None, 0.0, ""


def _find_location(header: str) -> str | None:
    for line in header.split("\n"):
        labelled = re.match(r"(?i)\s*(?:location|address|city)\s*[:\-]\s*(.{3,80})", line)
        if labelled:
            return labelled.group(1).strip()
        # OCR often reads a "|" separator as "I" or "l".
        for part in re.split(r"\t+|\s{2,}|\s*[|•]\s*|\s+[Il]\s+", line):
            part = part.strip()
            if _LOCATION.match(part) and not TITLE.search(part) and not education.degree_in(part):
                if not match_line(part, in_skill_section=False):
                    return part
    return None


def _find_headline(header: str, data: ResumeData) -> str | None:
    for line in header.split("\n")[:10]:
        for part in re.split(r"\t+|\s{2,}|\s*[|]\s*", line):
            part = part.strip(" •")
            if data.full_name and part.lower().startswith(data.full_name.lower()):
                part = part[len(data.full_name):].strip(" -,")  # "Jane Doe - Data Analyst"
            if TITLE.search(part) and len(part) <= 90 and part.lower() != (data.full_name or "").lower():
                if not part.endswith("."):
                    return part
    return next((e.title for e in data.experience if e.title), None)


# --- Text helpers ------------------------------------------------------------------------------


def _paragraph(text: str) -> str | None:
    joined = re.sub(r"\s+", " ", text.replace("•", " ")).strip()
    return joined[:4000] or None


def _collect_bullets(lines: list[str]) -> list[str]:
    """Join wrapped lines back into the bullet or paragraph they belong to."""
    items: list[str] = []
    fresh = True
    for line in lines:
        text = line.strip()
        if not text:
            fresh = True
            continue
        if text.startswith("•"):
            items.append(text.lstrip("• ").strip())
        elif fresh or not items or (items[-1].endswith(".") and text[:1].isupper()):
            items.append(text)
        else:
            items[-1] = f"{items[-1]} {text}"
        fresh = False
    return [piece for item in items if len(item) > 2 for piece in _pieces(re.sub(r"\s+", " ", item))]


def _pieces(text: str, limit: int = 4000) -> list[str]:
    """Text without any line breaks arrives as one huge item. Split it instead of losing the end."""
    pieces = []
    while len(text) > limit:
        cut = max(text.rfind(". ", 0, limit) + 1, 0) or max(text.rfind(" ", 0, limit), 0) or limit
        pieces.append(text[:cut].strip())
        text = text[cut:].strip()
    return [*pieces, text] if text else pieces


# --- Experience --------------------------------------------------------------------------------


def _is_header_line(line: str) -> bool:
    text = line.strip()
    return bool(text) and not text.startswith("•") and len(text) <= 110 \
        and len(text.split()) <= 14 and not text.endswith((".", ";")) and not text[0].islower()


def _dates_a_role(line: str) -> bool:
    """Whether the dates in a line belong to a job title or employer, not to a sentence such as
    "Led the migration from 2021 to 2022"."""
    found = dates.find_range(line) if len(line) <= 140 else None
    if not found:
        return False
    before, after = line[: found[3][0]].strip("• \t"), line[found[3][1]:].strip()
    words = len(before.split()) + len(after.split())
    if before[:1].islower() or (line.rstrip().endswith(".") and words > 8):
        return False
    if re.search(r"\b(?:from|between|during|in|since|for|of)$", before, re.IGNORECASE) or line.startswith("•"):
        return bool(TITLE.search(before) or TITLE.search(after)) and words <= 12
    return True


def _parse_experience(text: str) -> list[ExperienceItem]:
    lines = text.split("\n")
    anchors = [i for i, line in enumerate(lines) if _dates_a_role(line)]
    # Roles are set out alike. When some stand on lines of their own, a bullet is not a role.
    anchors = [i for i in anchors if not lines[i].startswith("•")] or anchors
    if not anchors:
        return _undated_experience(lines)

    blocks: list[tuple[int, int, int]] = []  # header start, header end (exclusive), anchor
    floor = 0
    for order, anchor in enumerate(anchors):
        start = anchor
        while start > floor and anchor - start < 2 and _is_header_line(lines[start - 1]):
            start -= 1
        # Details may also follow the date line: "Jan 2020 - Present" then "Acme Ltd".
        end = anchor + 1
        limit = anchors[order + 1] if order + 1 < len(anchors) else len(lines)
        span = dates.find_range(lines[anchor])[3]
        header_text = "\t".join([*lines[start:anchor], lines[anchor][: span[0]], lines[anchor][span[1]:]])
        while end < limit and end - anchor <= 2 and _is_header_line(lines[end]) and len(
            lines[end]
        ) <= 80 and not (TITLE.search(header_text) and len(_split_parts(header_text)) >= 2):
            # With a title already there, only something as short as an employer's name belongs to it.
            if TITLE.search(header_text) and len(lines[end].split()) > 7:
                break
            # Do not swallow the next role's own header.
            if end + 1 < len(lines) and end + 1 in anchors and end + 1 != anchor:
                break
            header_text += "\t" + lines[end]
            end += 1
        blocks.append((start, end, anchor))
        floor = end

    items = []
    for order, (start, end, anchor) in enumerate(blocks):
        stop = blocks[order + 1][0] if order + 1 < len(blocks) else len(lines)
        found = dates.find_range(lines[anchor])
        first, last, is_current, span = found
        head = [*lines[start:anchor], lines[anchor][: span[0]] + "\t" + lines[anchor][span[1]:],
                *lines[anchor + 1: end]]
        title, company = _title_and_company(head)
        items.append(ExperienceItem(
            title=title, company=company, start=first, end=last, is_current=is_current,
            highlights=_collect_bullets(lines[end:stop])[:60],
        ))
    return items


def _undated_experience(lines: list[str]) -> list[ExperienceItem]:
    items: list[ExperienceItem] = []
    body: list[str] = []

    def close() -> None:
        if items:
            items[-1].highlights = _collect_bullets(body)[:60]
        body.clear()

    for line in lines:
        if _is_header_line(line) and TITLE.search(line):
            close()
            title, company = _title_and_company([line])
            items.append(ExperienceItem(title=title, company=company))
        else:
            body.append(line)
    if not items and any(ln.strip() for ln in lines):
        items.append(ExperienceItem())
    close()
    return items


def _split_parts(text: str) -> list[str]:
    parts = [p.strip(" ,.-()") for p in _PARTS.split(text.lstrip("• "))]
    return [p for p in parts if len(p) > 1]


def _title_and_company(head: list[str]) -> tuple[str | None, str | None]:
    parts = [p for line in head for p in _split_parts(line)]
    # "Software Engineer, Acme Ltd" -> two parts, but keep "Engineer, Platform" whole.
    expanded: list[str] = []
    for part in parts:
        first, comma, rest = part.partition(", ")
        if comma and TITLE.search(first) and not TITLE.search(rest) and rest[:1].isupper() or comma and TITLE.search(rest) and not TITLE.search(first):
            expanded += [first, rest]
        else:
            expanded.append(part)
    title = next((p for p in expanded if TITLE.search(p) and not _COMPANY_HINT.search(p)), None) \
        or next((p for p in expanded if TITLE.search(p)), None)
    others = [p for p in expanded if p != title and not _LOCATION.match(p)
              and not re.fullmatch(r"(?i)remote|hybrid|on-?site|full[- ]time|part[- ]time|contract|freelance", p)]
    if title is None and others:  # a title we do not know: take what does not look like an employer
        title = next((p for p in others if not _COMPANY_HINT.search(p)), others[0])
        others.remove(title)
    if title is None:  # "Falconer, Highland Estate" has the shape of a place
        title, _, rest = next((p for p in expanded if _LOCATION.match(p)), "").partition(", ")
        title, others = title or None, [rest] if rest else []
    company = next((p for p in others if _COMPANY_HINT.search(p)), None) or (others[0] if others else None)
    return title and title[:300], company and company[:300]


# --- Education ---------------------------------------------------------------------------------


def _join_wrapped_degrees(lines: list[str]) -> list[str]:
    """Narrow columns break "Bachelor of Science in / Mathematics" over two lines."""
    joined: list[str] = []
    for line in lines:
        previous = joined[-1] if joined else ""
        open_ended = re.search(r"\b(?:in|of|and|&)$|,$", previous) and education.degree_in(previous)
        leftover = (education.degree_in(previous) and len(line.split()) <= 2 and line[:1].isupper()
                    and not re.search(r"\d", previous + line) and re.search(r"\b(?:in|of)\b", previous)
                    and not education.INSTITUTION.search(previous + " " + line))
        if line and previous and (open_ended or leftover) and not education.degree_in(line):
            joined[-1] = f"{previous} {line}"
        else:
            joined.append(line)
    return joined


def _parse_education(text: str) -> list[EducationItem]:
    lines = _join_wrapped_degrees([ln.strip("• \t") for ln in text.split("\n")])
    groups: list[list[str]] = []
    has_degree = has_school = school_leaver = False
    for line in lines:
        if not line:
            continue
        degree = education.degree_in(line)
        level = degree[0] if degree else None
        school = education.names_institution(line)
        # "Lincoln High School" under "High School Diploma" names the place, not a second diploma.
        same = level == "high_school" and school_leaver and school and not has_school
        # A second degree, or a second institution, starts a new entry.
        if not groups or (degree and has_degree and not same) or (school and has_school):
            groups.append([])
            has_degree = has_school = False
        groups[-1].append(line)
        school_leaver = level == "high_school"
        has_degree = has_degree or bool(degree)
        has_school = has_school or school
    return [item for group in groups if (item := _education_item(group))]


def _education_item(lines: list[str]) -> EducationItem | None:
    level, degree_text, field, institution = "none", None, None, None
    for line in lines:
        found = education.degree_in(line)
        if found and level == "none":
            level = found[0]
            no_dates = re.sub(r"\(?\b(?:expected|graduated)?:?\s*" + dates.YEAR.pattern + r".*$", "",
                              dates.RANGE.sub("", line), flags=re.I)
            pieces = [p for p in re.split(r"\t+|\s{2,}|\s*\|\s*|\s+-\s+", no_dates) if p.strip()]
            piece = next((p for p in pieces if education.degree_in(p)), no_dates)
            chunks = piece.split(", ")
            keep = chunks[:1]
            for chunk in chunks[1:]:  # stop at the institution; its city follows it
                if education.names_institution(chunk):
                    break
                keep.append(chunk)
            degree_text = ", ".join(keep[:2]).strip(" ,.-(")
            match = re.search(
                r"\b(?:in|of)\s+(?:science\s+in\s+|arts\s+in\s+|engineering\s+in\s+)?([A-Z][\w&,' -]+)",
                degree_text)
            field = match.group(1) if match else (
                _field_after(degree_text, found[1].re) or education.field_in_abbreviation(degree_text))
        if institution is None and education.INSTITUTION.search(line):
            pieces = re.split(r"\t+|\s{2,}|\s*\|\s*|\s+-\s+|,\s+", dates.RANGE.sub("", line))
            institution = next((p.strip() for p in pieces if education.names_institution(p)), None)
    years = [int(y) for line in lines for y in dates.YEAR.findall(line)]
    if level == "none" and institution is None:
        return None
    if field:
        field = re.sub(r"^(?:Science|Arts|Engineering|Technology)\s+(?:in\s+)?(?=[A-Z])", "", field)
        field = re.split(r"\s+(?:from|at|with|and minor)\s+|\(|,\s*(?:gpa|cgpa)", field, flags=re.I)[0]
        field = field.strip(" ,.-") or None
    return EducationItem(
        degree=degree_text and degree_text[:300], level=level, field=field and field[:300],
        institution=institution and institution[:300], year=str(max(years)) if years else None,
    )


def _field_after(degree: str, pattern: re.Pattern[str]) -> str | None:
    rest = pattern.sub("", degree, count=1).strip(" .,-:()")
    return rest if len(rest) > 2 and rest[0].isupper() else None


# --- Other sections ----------------------------------------------------------------------------


def _parse_certifications(text: str) -> list[CertificationItem]:
    lines = text.split("\n")
    if any(ln.startswith("•") for ln in lines):
        lines = _collect_bullets(lines)
    items = []
    for line in lines:
        line = line.strip("• \t")
        if len(line) < 3 or len(line) > 200:
            continue
        year = dates.YEAR.search(line)
        bare = re.sub(rf"\(?\b(?:{dates.MONTH}\.?,?\s+)?{dates.YEAR.pattern}\)?", "", line, flags=re.I)
        parts = [p.strip(" ,()-") for p in re.split(r"\t+|\s{2,}|\s*\|\s*|,\s+", bare)]
        parts = [p for p in parts if p]
        if len(parts) == 1:  # "Name - Issuer", used only when nothing else separates them
            parts = [p.strip() for p in re.split(r"\s+-\s+", parts[0], maxsplit=1)]
        if parts:
            items.append(CertificationItem(
                name=parts[0], issuer=parts[1] if len(parts) > 1 else None,
                year=year.group(0) if year else None,
            ))
    return items[:60]


def _parse_projects(text: str) -> list[ProjectItem]:
    raw: list[tuple[str, list[str]]] = []
    lines = [ln for ln in text.split("\n")]
    has_plain_titles = any(
        ln.strip() and not ln.startswith("•") and i + 1 < len(lines) and lines[i + 1].startswith("•")
        for i, ln in enumerate(lines)
    )
    previous_blank = True
    for line in lines:
        stripped = line.strip()
        if not stripped:
            previous_blank = True
            continue
        is_bullet = stripped.startswith("•")
        content = stripped.lstrip("• ").strip()
        if has_plain_titles:
            starts = not is_bullet and _is_header_line(content) and (
                previous_blank or not raw or raw[-1][1][-1:] == [] or bool(raw[-1][1]))
        else:
            starts = is_bullet or previous_blank
        if starts:
            raw.append((content, []))
        elif raw:
            raw[-1][1].append(line)
        previous_blank = False

    items = []
    for title, body in raw:
        title = dates.RANGE.sub("", title).strip()
        name, _, description = title.partition(": ")
        if not description:
            pieces = re.split(r"\t+|\s{2,}|\s+-\s+|\s*\|\s*", title, maxsplit=1)
            name, description = pieces[0], pieces[1] if len(pieces) > 1 else ""
        if len(name) > 120:
            name, description = name[:80].rsplit(" ", 1)[0], title
        highlights = _collect_bullets(body)
        technologies = {s for ln in (title, *highlights) for s, _ in match_line(ln, in_skill_section=True)}
        if name.strip(" -"):
            items.append(ProjectItem(
                name=name.strip(" -"), description=description.strip()[:4000], highlights=highlights[:40],
                technologies=sorted(technologies),
            ))
    return items[:60]


def _parse_languages(sections: dict[str, str]) -> tuple[list[LanguageItem], str]:
    def scan(text: str, need_level: bool) -> list[LanguageItem]:
        found: dict[str, LanguageItem] = {}
        for part in re.split(r"[\n,;|\t•]+", text):
            match = _LANGUAGE.search(part)
            level = _LEVEL.search(part)
            if match and (level or not need_level) and len(part) < 80:
                name = match.group(1).capitalize()
                found.setdefault(name, LanguageItem(
                    name=name, level=level.group(1).capitalize() if level else None))
        return list(found.values())

    if "languages" in sections:
        return scan(sections["languages"], need_level=False), "languages"
    rest = "\n".join(sections.get(s, "") for s in ("header", "skills", "personal", "summary"))
    return scan(rest, need_level=True), "elsewhere"
