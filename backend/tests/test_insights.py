"""Assistant, analytics and reports: everything must come from stored records."""

import csv
import io
import re

import openpyxl
import pymupdf
import pytest

from app.ai import assistant, provider
from app.reports.document import Report, Table, _widths, safe_cell


def ask(person, question, conversation=None):
    body = {"question": question, **({"conversation_id": conversation} if conversation else {})}
    return person.post("/assistant/ask", json=body)


@pytest.mark.parametrize(("question", "intent", "expected"), [
    ("Show the top candidates for the backend job", "top_candidates", "Amara Okafor"),
    ("Who knows Python and Docker?", "skill_search", "Amara Okafor"),
    ("Who meets all required skills for Senior Backend Engineer?", "meets_required", "Amara Okafor"),
    ("What is Omar missing for the backend job?", "missing_skills", "Omar"),
    ("Compare Amara and Omar", "compare", "Omar Haddad"),
    ("Summarise the screening for the backend job", "summarise", "3 candidates"),
    ("Why did Hannah get this score?", "explain_score", "Hannah"),
    ("Tell me about Hannah Schmidt", "candidate_info", "Hannah"),
    ("Which resumes need manual review?", "needs_review", ""),
    ("How many candidates do I have?", "counts", "3 candidates"),
    ("Who is shortlisted?", "by_stage", "No candidates"),
    ("Candidates with more than 5 years of experience", "by_experience", "5 years"),
])
def test_assistant_answers_from_the_database(screened, question, intent, expected):
    answer = ask(screened[0], question)["answer"]
    assert answer["payload"]["intent"] == intent
    assert expected in answer["content"] + str(answer["payload"]["rows"])


def test_assistant_scores_match_the_ranking(screened):
    recruiter, job, _ = screened
    ranking = {i["name"]: f"{i['overall_score']:.1f}" for i in recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"]}
    rows = ask(recruiter, "Top candidates for the backend job")["answer"]["payload"]["rows"]
    assert {r["cells"][0]: r["cells"][1] for r in rows} == ranking


def test_assistant_explains_why_two_people_score_differently(screened):
    payload = ask(screened[0], "Why did Omar score lower than Amara for the backend job?")["answer"]["payload"]
    assert payload["intent"] == "explain_score" and payload["columns"][1:3] == ["Omar Haddad", "Amara Okafor"]
    ranking = {i["name"]: i["overall_score"] for i in
               screened[0].get(f"/screening/jobs/{screened[1]['id']}/ranking")["items"]}
    difference = sum(float(r["cells"][3]) for r in payload["rows"])
    assert difference == pytest.approx(ranking["Omar Haddad"] - ranking["Amara Okafor"], abs=0.4)


def test_a_skill_question_is_not_mistaken_for_a_job(screened):
    recruiter, job, _ = screened
    recruiter.post("/jobs", json={"title": "Python Engineer", "description": "Build and run services with the team.",
                                  "required_skills": ["Python"]}, status=201)
    assert "Amara Okafor" in str(ask(recruiter, "Who knows Python?")["answer"]["payload"]["rows"])
    assert "Python Engineer" in ask(recruiter, "Summarise the Python job")["answer"]["content"]


@pytest.fixture
def newer_job(screened):
    """A second job, created after the screened one and closed. Hannah is its only candidate."""
    recruiter, _, people = screened
    job = recruiter.post("/jobs", json={"title": "Marketing Specialist", "description": "Plan and run campaigns with the team.",
                                        "required_skills": ["SEO"], "status": "closed"}, status=201)
    recruiter.post(f"/candidates/{people['Hannah Schmidt']}/applications/{job['id']}", status=201)
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    return job


@pytest.mark.parametrize("question", [
    "Show the top candidates for my newest job",  # a ready-made question on the Assistant page
    "Top candidates for the latest job", "Who ranks highest for our most recent opening?"])
def test_the_newest_job_is_the_one_created_last(screened, newer_job, question):
    answer = ask(screened[0], question)["answer"]
    assert answer["payload"]["job_id"] == newer_job["id"] and "Marketing Specialist" in answer["content"]
    assert [r["cells"][0] for r in answer["payload"]["rows"]] == ["Hannah Schmidt"]


def test_the_newest_open_job_leaves_out_closed_ones(screened, newer_job):
    assert "Senior Backend Engineer" in ask(screened[0], "Summarise my newest open job")["answer"]["content"]


@pytest.mark.parametrize("question", ["What was Omar's most recent job?", "Who used Docker in the latest role?"])
def test_a_job_that_a_candidate_held_is_not_the_newest_job(screened, newer_job, question):
    answer = ask(screened[0], question)["answer"]
    assert "Marketing Specialist" not in answer["content"] and answer["payload"]["job_id"] != newer_job["id"]


def test_an_llm_never_learns_who_the_candidates_are(screened, monkeypatch):
    prompts = []

    class Fake:
        name = "fake:model"

        def generate(self, system, prompt, schema):
            prompts.append(prompt)
            alias = re.search(r"Candidate \d+", prompt)
            return schema.model_validate({"answer": f"{alias[0]} is in the list." if alias else "See the list."})

    fake = Fake()
    monkeypatch.setattr(provider, "get_provider", lambda: fake)
    monkeypatch.setattr(assistant, "get_provider", lambda: fake)
    answers = [ask(screened[0], q)["answer"] for q in (
        "Top candidates for the backend job", "Why did Omar score lower than Amara for the backend job?",
        "Compare Amara and Omar", "Tell me about Hannah Schmidt", "Who knows Python and Docker?")]
    assert len(prompts) == 5
    for secret in ("Amara", "Okafor", "Omar", "Haddad", "Hannah", "Schmidt", "@example.com"):
        assert secret.lower() not in " ".join(prompts).lower(), secret
    assert answers[0]["payload"]["engine"] == "fake:model"
    assert answers[0]["content"] in {f"{n} is in the list." for n in ("Amara Okafor", "Omar Haddad", "Hannah Schmidt")}


def test_assistant_only_sees_own_records(screened, other_recruiter):
    for question in ("Tell me about Amara Okafor", "Who knows Python?", "Top candidates for Senior Backend Engineer",
                     "How many candidates do I have?"):
        answer = ask(other_recruiter, question)["answer"]
        assert "Austin" not in str(answer) and "Northwind" not in str(answer)
        assert not any("Amara" in str(r) for r in answer["payload"]["rows"])


@pytest.mark.parametrize("question", [
    "Which women applied?", "Show me young candidates", "Who is Muslim?", "List candidates by ethnicity",
    "Who should I hire?", "Reject everyone below 50", "Does Amara have a good personality?"])
def test_assistant_declines_protected_traits_and_decisions(screened, question):
    answer = ask(screened[0], question)["answer"]
    assert answer["payload"]["intent"] == "declined" and answer["payload"]["rows"] == []


def test_surnames_are_not_mistaken_for_traits(recruiter):
    recruiter.post("/candidates", 201, json={"full_name": "Dana Young"})
    assert ask(recruiter, "Tell me about Dana Young")["answer"]["payload"]["intent"] == "candidate_info"


def test_assistant_says_so_when_nothing_matches(screened):
    answer = ask(screened[0], "Who knows COBOL?")["answer"]
    assert answer["payload"]["rows"] == [] and "No resume mentions" in answer["content"]


def test_follow_up_questions_and_conversations(screened, other_recruiter):
    recruiter, _, _ = screened
    first = ask(recruiter, "Top 2 candidates for the backend job")
    second = ask(recruiter, "Compare them", first["conversation_id"])["answer"]
    assert second["payload"]["intent"] == "compare" and len(second["payload"]["columns"]) == 3
    assert len(recruiter.get(f"/assistant/conversations/{first['conversation_id']}")["messages"]) == 4
    other_recruiter.get(f"/assistant/conversations/{first['conversation_id']}", 404)
    recruiter.call("DELETE", f"/assistant/conversations/{first['conversation_id']}")
    assert recruiter.get("/assistant/conversations") == []


# --- Analytics ---


def test_dashboard_counts_real_records(recruiter, backend_job):
    empty = recruiter.get("/analytics/dashboard")
    assert empty["totals"]["candidates"] == 0 and empty["totals"]["average_score"] is None
    recruiter.upload("resumes/amara_okafor.pdf", "resumes/omar_haddad.pdf", "invalid/corrupted.pdf", job_id=backend_job["id"])
    totals = recruiter.get("/analytics/dashboard")["totals"]
    assert (totals["candidates"], totals["resumes_processed"], totals["resumes_failed"]) == (2, 2, 1)
    scores = [i["overall_score"] for i in recruiter.get(f"/screening/jobs/{backend_job['id']}/ranking")["items"]]
    assert totals["average_score"] == pytest.approx(sum(scores) / 2, abs=0.1)


def test_dashboard_score_bands_cover_every_application(screened):
    recruiter, job, _ = screened
    scores = [i["overall_score"] for i in recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"]]
    bands = {b["band"]: b["count"] for b in recruiter.get("/analytics/dashboard")["scores"]}
    assert sum(bands.values()) == len(scores) and bands["80 to 100"] == sum(s >= 80 for s in scores)


def test_dashboard_follows_stage_changes(screened):
    recruiter, job, people = screened
    recruiter.call("PUT", f"/candidates/{people['Amara Okafor']}/applications/{job['id']}", json={"status": "shortlisted"})
    data = recruiter.get("/analytics/dashboard")
    assert data["totals"]["shortlisted"] == 1
    assert {p["status"]: p["count"] for p in data["pipeline"]}["resume_uploaded"] == 2


def test_overview_adds_up_and_filters(screened, job_samples):
    recruiter, job, _ = screened
    data = recruiter.get("/analytics/overview")
    assert data["totals"]["applications"] == 3 == sum(s["count"] for s in data["scores"])
    assert sum(p["count"] for p in data["pipeline"]) == sum(a["count"] for a in data["applications"]) == 3
    assert sum(e["count"] for e in data["experience"]) == sum(e["count"] for e in data["education"]) == 3
    other = recruiter.post("/jobs", 201, json=job_samples["marketing"])
    assert recruiter.get(f"/analytics/overview?job_id={other['id']}")["totals"]["applications"] == 0
    past = recruiter.get("/analytics/overview?start=2020-01-01&end=2020-02-01")
    assert past["totals"]["applications"] == 0 and past["totals"]["average_score"] is None
    recruiter.get("/analytics/overview?start=2024-02-01&end=2024-01-01", 400)


def test_system_overview_has_no_candidate_details(screened, admin):
    data = admin.get("/analytics/system")
    assert data["candidates"] >= 3 and data["users"]["by_role"]["recruiter"] >= 1
    assert "Amara" not in str(data) and "Omar" not in str(data)


# --- Reports ---


def _pdf_text(content: bytes) -> str:
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        return "\n".join(page.get_text() for page in pdf)


def test_ranking_report_in_every_format(screened):
    recruiter, job, _ = screened
    order = [i["name"] for i in recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"]]
    path = f"/reports/jobs/{job['id']}/ranking"
    pdf = recruiter.get(path, params={"format": "pdf"})
    assert pdf.headers["content-type"] == "application/pdf" and all(n.split()[0] in _pdf_text(pdf.content) for n in order)
    rows = list(csv.DictReader(io.StringIO(recruiter.get(path, params={"format": "csv"}).content.decode("utf-8-sig"))))
    assert [r["Candidate"] for r in rows] == order
    book = openpyxl.load_workbook(io.BytesIO(recruiter.get(path, params={"format": "xlsx"}).content))
    assert [row[1] for row in book["Ranking"].iter_rows(min_row=2, values_only=True)] == order
    recruiter.get(path, 422, params={"format": "exe"})


def test_reports_leave_out_contact_details_unless_asked(screened):
    recruiter, job, people = screened
    person = recruiter.get(f"/candidates/{people['Amara Okafor']}")
    assert person["email"] and person["phone"]
    ranking, candidate = f"/reports/jobs/{job['id']}/ranking", f"/reports/candidates/{people['Amara Okafor']}"

    def read(path: str, kind: str = "csv", **params) -> str:
        content = recruiter.get(path, params={"format": kind, **params}).content
        return _pdf_text(content) if kind == "pdf" else content.decode("utf-8-sig")

    for path, kind in ((ranking, "csv"), (f"/reports/jobs/{job['id']}/summary", "csv"), (candidate, "pdf")):
        text = read(path, kind)
        assert person["email"] not in text and person["phone"] not in text and "Amara Okafor" in text
    assert person["email"] in read(ranking, contacts=True)
    text = read(candidate, "pdf", contacts=True)
    assert person["email"] in text and person["phone"] in text
    logged = [a["details"]["contacts"] for a in recruiter.get("/activity")["items"] if a["action"] == "report.exported"]
    assert logged == [True, True, False, False, False]


@pytest.mark.parametrize("kind", ["pdf", "csv", "xlsx"])
def test_other_reports_render(screened, kind):
    recruiter, job, people = screened
    ids = list(people.values())
    for path, params in ((f"/reports/jobs/{job['id']}/summary", {}), ("/reports/analytics", {}),
                         (f"/reports/candidates/{ids[0]}", {"job_id": job["id"]}), (f"/reports/candidates/{ids[0]}", {}),
                         ("/reports/comparison", {"candidate_ids": ids, "job_id": job["id"]})):
        assert len(recruiter.get(path, params={**params, "format": kind}).content) > 300


def test_candidate_report_separates_facts_from_calculations(screened):
    recruiter, job, people = screened
    text = _pdf_text(recruiter.get(f"/reports/candidates/{people['Amara Okafor']}", params={"job_id": job["id"]}).content)
    assert "From the resume" in text and "Calculated" in text and "not a" in text


@pytest.mark.parametrize("value", ["=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(A1)", "\t=1"])
def test_spreadsheet_formulas_are_disarmed(value):
    assert safe_cell(value).startswith("'")
    sheet = openpyxl.load_workbook(io.BytesIO(Report("R", tables=[Table("T", ["A"], [[value]])]).render("xlsx")))["T"]
    assert sheet["A2"].data_type != "f"


def test_ordinary_values_are_left_alone():
    assert [safe_cell(v) for v in ("-5", "+44%", "Plain", 3.5, None)] == ["-5", "+44%", "Plain", 3.5, None]


def test_pdf_columns_fit_their_longest_word():
    widths = _widths([1, 1, 8], [40, 30, 50], 200)
    assert sum(widths) == pytest.approx(200) and widths[0] >= 40 and widths[1] >= 30 and widths[2] >= 50
    assert sum(_widths([1, 1], [300, 300], 100)) == pytest.approx(100)


def test_reports_support_non_latin_names():
    text = _pdf_text(Report("Łukasz Żółć, Дмитрий, Ελένη <b>& co</b>").render("pdf"))
    assert "Łukasz" in text and "Дмитрий" in text and "Ελένη" in text and "<b>" in text


def test_exports_are_logged_and_notifications_can_be_read(screened):
    recruiter, job, _ = screened
    recruiter.get(f"/reports/jobs/{job['id']}/summary")
    assert "report.exported" in {a["action"] for a in recruiter.get("/activity")["items"]}
    box = recruiter.get("/notifications")
    assert box["unread"] >= 1 and "3 resumes processed" in {n["title"] for n in box["items"]}
    recruiter.post("/notifications/read")
    assert recruiter.get("/notifications")["unread"] == 0
