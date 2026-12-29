"""Text extraction and structured parsing of the sample resumes."""

import json
import time

import pymupdf
import pytest

from app.nlp import dates, education, extraction
from app.nlp.advert import read_advert
from app.nlp.extraction import TEXT_MIME, ExtractionError, clean_text, detect_type, extract
from app.nlp.parser import parse_resume
from app.nlp.reader import Reader
from app.nlp.schema import ResumeData
from app.nlp.sections import heading_of
from tests.conftest import SAMPLES

EXPECTED = {
    "amara_okafor.pdf": ("Amara Okafor", "bachelor", {"Python", "PostgreSQL", "AWS", "Docker"}),
    "daniel_reyes.docx": ("Daniel Reyes", None, {"React", "TypeScript"}),
    "ethan_brooks_scanned.pdf": ("Ethan Brooks", "bachelor", {"Python", "PostgreSQL"}),
    "fatima_siddiqui.pdf": ("Fatima Siddiqui", "bachelor", {"SQL", "Python", "Excel"}),
    "hannah_schmidt.pdf": ("Hannah Schmidt", None, {"SEO"}),
    "lucas_ferreira.docx": ("Lucas Ferreira", None, {"Java"}),
    "mei_lin_zhou.pdf": ("Mei Lin Zhou", None, {"SQL"}),
    "priya_nair.pdf": ("Priya Nair", None, {"React", "JavaScript"}),
}


@pytest.mark.parametrize("name", EXPECTED)
def test_sample_resumes(parsed, name):
    full_name, level, skills = EXPECTED[name]
    data = parsed(name)
    assert data.full_name == full_name
    assert "@" in data.email and data.phone
    assert skills <= {s.name for s in data.skills}
    assert data.experience and all(e.title for e in data.experience)
    if level:
        assert level in {e.level for e in data.education}
    assert all(0 <= c.score <= 1 and c.reason for c in data.confidence.values())


def test_scanned_resume_uses_ocr():
    document = extract((SAMPLES / "resumes/ethan_brooks_scanned.pdf").read_bytes())
    assert document.ocr_used and "Brooks" in document.text
    assert any("scan" in w for w in document.warnings)


def test_missing_details_are_reported_not_invented(parsed):
    data = parsed("tomasz_kowalski.pdf")
    assert data.email is None and data.phone is None and data.education == []
    assert {"email", "phone", "education"} <= set(data.missing)


@pytest.mark.parametrize("name", ["empty", "corrupted", "renamed_text_file", "password_protected"])
def test_invalid_files_raise_a_clear_error(name):
    with pytest.raises(ExtractionError):
        extract((SAMPLES / "invalid" / f"{name}.pdf").read_bytes())


@pytest.mark.parametrize(("text", "expected"), [
    ("Jan 2020 - Mar 2022", ("2020-01", "2022-03", False)),
    ("06/2018 – 12/2019", ("2018-06", "2019-12", False)),
    ("March 2021 to Present", ("2021-03", None, True)),
    ("2015 - 2017", ("2015", "2017", False)),
])
def test_date_ranges(text, expected):
    found = dates.find_range(clean_text(text))
    assert found[:3] == expected


def test_overlapping_roles_are_counted_once():
    assert dates.covered_months([(0, 24), (12, 36), (48, 60)]) == 48


@pytest.mark.parametrize(("text", "level"), [
    ("Bachelor of Science in Computer Science", "bachelor"), ("M.Sc. Data Science", "master"),
    ("PhD in Physics", "doctorate"), ("BBA in Finance", "bachelor"),
])
def test_degrees(text, level):
    assert education.degree_in(text)[0] == level


@pytest.mark.parametrize("text", ["Boston, MA", "Worked as a team lead", "Be careful with data"])
def test_everyday_text_is_not_a_degree(text):
    assert education.degree_in(text) is None


def test_plain_text_resume():
    data = parse_resume("""Jordan Lee
jordan.lee@example.com | +1 555 010 9999
SUMMARY
Data engineer.
EXPERIENCE
Data Engineer, Acme Corp
Jan 2020 - Dec 2022
• Built Airflow pipelines in Python
SKILLS
Python, k8s, Postgres
EDUCATION
BSc Computer Science, Example University, 2019""")
    names = {s.name for s in data.skills}
    assert {"Python", "Kubernetes", "PostgreSQL"} <= names  # synonyms are normalised
    role = data.experience[0]
    assert (role.title, role.company, role.start, role.end) == ("Data Engineer", "Acme Corp", "2020-01", "2022-12")
    assert dates.total_months(data.experience) == 36


def test_text_without_structure_does_not_crash():
    for text in ("", "???", "lorem ipsum " * 400, "\n".join("•" for _ in range(50)), "A" * 5000):
        data = parse_resume(text)
        assert data.missing


def test_all_samples_have_a_job_file():
    assert len(json.loads((SAMPLES / "jobs.json").read_text(encoding="utf-8"))) == 4


RESUME = """Jordan Lee
jordan.lee@example.com | +1 555 010 9999
{extra}
EXPERIENCE
Data Engineer, Acme Corp
Jan 2020 - Dec 2022
{body}
SKILLS
Python, SQL
EDUCATION
BSc Computer Science, Example University, 2019"""


def person(**parts) -> ResumeData:
    return parse_resume(clean_text(RESUME.format(**{"extra": "", "body": "\u2022 Built data pipelines", **parts})))


# --- Unusual content is kept or reported, and never breaks a stored resume ---


@pytest.mark.parametrize("parts", [
    {"extra": "https://example.com/?u=" + "a" * 400},
    {"body": "worked on many different data things and more\n" * 120},
    {"body": "word " * 3000},
    {"extra": "Location: " + "b" * 900},
])
def test_very_long_details_can_be_stored_and_read_back(parts):
    data = person(**parts)
    assert ResumeData.model_validate(data.model_dump()) == data
    assert data.full_name == "Jordan Lee" and data.experience[0].company == "Acme Corp"


def test_long_text_without_line_breaks_is_split_not_lost():
    data = person(body="word " * 3000)
    assert sum(len(h.split()) for h in data.experience[0].highlights) == 3000


def test_a_stored_link_that_is_too_long_does_not_block_the_resume():
    stored = {"links": ["https://example.com/" + "a" * 400, "github.com/jordan"]}
    assert ResumeData.model_validate(stored).links == ["github.com/jordan"]


def test_cleaning_time_grows_with_the_text_not_with_its_square():
    started = time.perf_counter()
    assert clean_text("a" + " " * 200_000 + "\nb") == "a\nb"
    assert time.perf_counter() - started < 1


# --- Files ---


def test_an_enormous_page_is_not_drawn_for_ocr(monkeypatch):
    """Drawn at the normal resolution, this 200 inch page would need more than 5 GB."""
    monkeypatch.setattr(extraction, "_ocr_page", lambda *_: pytest.fail("the page was drawn"))
    with pymupdf.open() as pdf:
        pdf.new_page(width=14400, height=14400).draw_line((0, 0), (10, 10))
        pdf.new_page().insert_text((50, 50), "Jordan Lee, data engineer with experience in Python, SQL and dashboards")
        document = extract(pdf.tobytes())
    assert "Jordan Lee" in document.text and "too large" in document.warnings[0]


def test_ocr_resolution_is_lowered_for_large_pages():
    with pymupdf.open() as pdf:
        assert extraction._ocr_resolution(pdf.new_page()) == 220  # A4
        assert 100 <= extraction._ocr_resolution(pdf.new_page(width=2384, height=3370)) < 220  # A0


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_plain_text_files(encoding):
    data = RESUME.format(extra="Zo\u00eb \u2013 M\u00fcnchen", body="\u2022 Built data pipelines").encode(encoding)
    assert detect_type(data, "resume.TXT") == TEXT_MIME
    document = extract(data, TEXT_MIME)
    assert "Zo\u00eb - M\u00fcnchen" in document.text
    assert parse_resume(document.text).experience[0].highlights == ["Built data pipelines"]


@pytest.mark.parametrize(("data", "name"), [
    (b"just some text", "resume.pdf"), (b"just some text", "resume"), (bytes(range(256)), "resume.txt"),
    (b"MZ\x90\x00\x03", "resume.txt"),
])
def test_other_content_is_not_taken_for_plain_text(data, name):
    assert detect_type(data, name) is None


def test_a_very_long_file_is_read_in_part_with_a_warning():
    document = extract(b"word " * 100_000, TEXT_MIME)
    assert len(document.text) <= 200_000 and "first part" in document.warnings[0]


def test_the_reader_process_survives_crashes_and_endless_files(monkeypatch):
    reader = Reader()
    data = (SAMPLES / "resumes/amara_okafor.pdf").read_bytes()
    try:
        assert reader.read(data) == extract(data)
        with pytest.raises(ExtractionError, match="not a readable"):
            reader.read(b"nothing useful")
        reader._process.kill()
        reader._process.wait()
        assert "Amara" in reader.read(data).text
        monkeypatch.setattr(extraction.get_settings(), "extraction_timeout_seconds", 0.05)
        with pytest.raises(ExtractionError, match="too long"):
            reader.read((SAMPLES / "resumes/ethan_brooks_scanned.pdf").read_bytes())
        monkeypatch.undo()
        assert "Amara" in reader.read(data).text
    finally:
        reader.close()


# --- Layouts and wording ---


def test_a_period_inside_a_sentence_is_not_a_job():
    data = person(body="\u2022 Led the migration from 2021 to 2022 of the platform\n\u2022 Built dashboards 2020 - 2021\n\n"
                       "Ran the support team from 2020 to 2021.")
    assert [(e.title, e.company) for e in data.experience] == [("Data Engineer", "Acme Corp")]
    assert len(data.experience[0].highlights) == 3


def test_jobs_listed_as_bullets_are_found():
    data = parse_resume(clean_text("Jordan Lee\nEXPERIENCE\n\u2022 Data Engineer, Acme Corp, 2019 - 2021\n"
                                   "\u2022 Data Analyst, Beta Ltd, 2016 - 2019"))
    assert [e.title for e in data.experience] == ["Data Engineer", "Data Analyst"]


@pytest.mark.parametrize(("line", "section"), [
    ("=== WORK EXPERIENCE ===", "experience"), ("## Education", "education"), ("*Skills*", "skills"),
    ("Skills (Technical)", "skills"), ("Experience & Projects", "experience"), ("Education / Certifications", "education"),
    ("3. Projects:", "projects"), ("Python & SQL", None), ("Skills I learned at Acme", None), ("Sales and Education", None),
])
def test_headings(line, section):
    assert heading_of(line) == section


@pytest.mark.parametrize(("top", "name"), [
    ("Jane Doe - jane@example.com - 555-010-9999", "Jane Doe"), ("Dr. John O'Neil, PhD\njohn@example.com", "John O'Neil"),
    ("Mrs Maria Garcia\nmaria@example.com", "Maria Garcia"), ("Madonna\nmadonna@example.com", "Madonna"),
    ("Jane Doe - Data Analyst\njane@example.com", "Jane Doe"), ("Confidential\njobs@example.com", None),
])
def test_names(top, name):
    data = parse_resume(clean_text(f"{top}\nSKILLS\nPython"))
    assert data.full_name == name
    if "Data Analyst" in top:
        assert data.headline == "Data Analyst"


@pytest.mark.parametrize(("line", "expected"), [
    ("BSCS, FAST University, 2016-2020", ("bachelor", "Computer Science", "FAST University")),
    ("BS in Mathematics, UC Berkeley, 2018", ("bachelor", "Mathematics", "UC Berkeley")),
    ("MBA, Georgia Tech, 2020", ("master", "Business Administration", "Georgia Tech")),
])
def test_education_entries(line, expected):
    school = parse_resume(f"Jordan Lee\nEDUCATION\n{line}").education[0]
    assert (school.level, school.field, school.institution) == expected


# --- Job adverts ---


def test_reading_a_job_advert():
    advert = read_advert("""Senior Backend Engineer - Berlin (m/f/d)
Location: Berlin, Germany
Full-time
About us
We have been in business for 20 years and our platform runs on Ruby.
About the role
You will own the payment services used by thousands of shops.
What you'll do
\u2022 Design REST APIs in Python
Requirements
\u2022 5+ years of professional experience in backend development
\u2022 2+ years of experience with Kubernetes
\u2022 Bachelor's or Master's degree in Computer Science or a related field
Nice to have
\u2022 Kafka
Benefits
\u2022 Free Excel training""")
    assert (advert.title, advert.location, advert.employment_type) == ("Senior Backend Engineer", "Berlin, Germany", "full_time")
    assert (advert.min_years, advert.education_level, advert.education_fields) == (5, "bachelor", ["Computer Science"])
    assert advert.required_skills == ["REST APIs", "Python", "Kubernetes"] and advert.preferred_skills == ["Apache Kafka"]
    assert advert.responsibilities == ["Design REST APIs in Python"] and len(advert.qualifications) == 3
    assert "payment services" in advert.description and "Ruby" not in advert.description


@pytest.mark.parametrize(("text", "years"), [
    ("We are a company with 20 years in business.", 0), ("Our team has 40 years of combined experience.", 0),
    ("Three to five years of experience in SQL.", 3), ("At least 2 yrs working with Python", 2),
    ("5 years of experience would be a plus.", 0),
])
def test_years_asked_for_in_an_advert(text, years):
    assert read_advert(text).min_years == years


@pytest.mark.parametrize(("line", "place"), [
    ("Gothenburg, full-time", "Gothenburg"), ("Leeds (permanent)", "Leeds"), ("Berlin, Germany | Part time", "Berlin, Germany"),
    ("Stratford-upon-Avon", "Stratford-upon-Avon"), ("Remote", "Remote"), ("Full-time", None)])
def test_the_location_of_an_advert_is_only_the_place(line, place):
    assert read_advert(f"Nurse\nLocation: {line}\n\nWe look after people.").location == place


def test_an_advert_that_says_nothing_yields_nothing():
    advert = read_advert("Come and join a friendly team that likes to help people every day.")
    assert advert.title is None and advert.education_level == "none" and not advert.required_skills
