"""The recruiter workflow through the API, from a job to a decision."""

import io

import docx
import pytest


def _scores(person, job_id, **params):
    return {i["name"]: i["overall_score"] for i in person.get(f"/screening/jobs/{job_id}/ranking", params=params)["items"]}


def test_upload_scores_and_ranks_candidates(screened):
    recruiter, job, _ = screened
    ranking = recruiter.get(f"/screening/jobs/{job['id']}/ranking")
    names = [i["name"] for i in ranking["items"]]
    assert names[0] == "Amara Okafor" and names[-1] == "Hannah Schmidt"
    assert [i["rank"] for i in ranking["items"]] == [1, 2, 3]
    assert not ranking["is_stale"] and ranking["unscored"] == 0
    detail = recruiter.get(f"/screening/jobs/{job['id']}/candidates/{ranking['items'][0]['candidate_id']}")
    assert len(detail["details"]["signals"]) == 5
    assert detail["details"]["signals"][1]["details"]["evidence"][0]["passage"]


def test_changing_the_job_changes_the_ranking(screened, job_samples):
    recruiter, job, _ = screened
    before = _scores(recruiter, job["id"])
    recruiter.call("PUT", f"/jobs/{job['id']}", json=job_samples["marketing"])
    assert recruiter.get(f"/screening/jobs/{job['id']}/ranking")["is_stale"]
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    after = _scores(recruiter, job["id"])
    assert not recruiter.get(f"/screening/jobs/{job['id']}/ranking")["is_stale"]
    assert max(before, key=before.get) == "Amara Okafor" and max(after, key=after.get) == "Hannah Schmidt"


def test_cosmetic_job_edits_do_not_make_scores_stale(screened, job_samples):
    recruiter, job, _ = screened
    recruiter.call("PUT", f"/jobs/{job['id']}", json={**job_samples["backend"], "location": "Berlin"})
    assert not recruiter.get(f"/screening/jobs/{job['id']}/ranking")["is_stale"]


def test_scores_from_older_scoring_rules_are_marked(screened, monkeypatch):
    recruiter, job, _ = screened
    monkeypatch.setattr("app.services.screening.ENGINE_VERSION", "next")
    assert recruiter.get(f"/screening/jobs/{job['id']}/ranking")["is_stale"]


def test_weights_can_be_changed_and_reset(screened):
    recruiter, job, _ = screened
    before = _scores(recruiter, job["id"])
    weights = {"keyword": 0, "semantic": 0, "skills": 0, "experience": 0, "education": 100}
    recruiter.call("PUT", f"/jobs/{job['id']}/weights", json={"weights": weights})
    assert recruiter.get(f"/screening/jobs/{job['id']}/ranking")["is_stale"]
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    item = recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"][0]
    assert item["overall_score"] == item["scores"]["education"]
    recruiter.call("PUT", f"/jobs/{job['id']}/weights", 422, json={"weights": dict.fromkeys(weights, 0)})
    recruiter.call("PUT", f"/jobs/{job['id']}/weights", json={"weights": None})
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    assert _scores(recruiter, job["id"]) == before


def test_recruiter_default_weights_apply_to_jobs_without_their_own(screened):
    recruiter, job, _ = screened
    preferences = recruiter.get("/preferences")
    assert preferences["uses_platform_weights"]
    recruiter.call("PUT", "/preferences", json={**preferences, "uses_platform_weights": False, "weights": {
        "keyword": 100, "semantic": 0, "skills": 0, "experience": 0, "education": 0}})
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    item = recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"][0]
    assert item["overall_score"] == item["scores"]["keyword"]


def test_ranking_filters_and_sorting(screened):
    recruiter, job, _ = screened
    assert list(_scores(recruiter, job["id"], q="omar")) == ["Omar Haddad"]
    assert list(_scores(recruiter, job["id"], min_score=90)) == ["Amara Okafor"]
    page = recruiter.get(f"/screening/jobs/{job['id']}/ranking", params={"page": 2, "page_size": 1})
    assert page["total"] == 3 and page["items"][0]["rank"] == 2
    by_education = recruiter.get(f"/screening/jobs/{job['id']}/ranking", params={"sort": "education"})["items"]
    values = [i["scores"]["education"] for i in by_education]
    assert values == sorted(values, reverse=True)
    everyone = recruiter.get(f"/screening/jobs/{job['id']}/ranking")["items"]
    wanted = everyone[0]["matched_skills"][:2]
    assert set(_scores(recruiter, job["id"], skill=wanted)) == {
        i["name"] for i in everyone if set(wanted) <= set(i["matched_skills"])}
    assert _scores(recruiter, job["id"], skill="No such skill") == {}
    years = {i["name"]: i["relevant_years"] or 0 for i in everyone}
    most = max(years.values())
    assert most > 0 and set(_scores(recruiter, job["id"], min_years=most)) == {n for n, y in years.items() if y >= most}
    assert next(iter(_scores(recruiter, job["id"], sort="years"))) == max(years, key=years.get)
    assert list(_scores(recruiter, job["id"], sort="name")) == sorted(years)
    assert set(_scores(recruiter, job["id"], education="master")) == {
        i["name"] for i in everyone if i["education_level"] in ("master", "doctorate")}
    recruiter.get(f"/screening/jobs/{job['id']}/ranking", 422, params={"education": "genius"})


def test_correcting_a_resume_updates_the_score_and_keeps_history(screened):
    recruiter, job, people = screened
    target = people["Omar Haddad"]
    resume = recruiter.get(f"/candidates/{target}")["resumes"][0]["id"]
    before = _scores(recruiter, job["id"])["Omar Haddad"]
    data = recruiter.get(f"/resumes/{resume}/data")["data"]
    known = {s["name"] for s in data["skills"]}
    data["skills"] += [{"name": s} for s in job["required_skills"] if s not in known]
    data["full_name"] = "Omar H. Haddad"
    saved = recruiter.call("PUT", f"/resumes/{resume}/data", json=data)
    assert saved["version_kind"] == "corrected" and saved["scores_refreshed"] == 1
    assert _scores(recruiter, job["id"])["Omar H. Haddad"] > before
    assert [v["kind"] for v in recruiter.get(f"/resumes/{resume}/versions")] == ["corrected", "parsed"]


def test_invalid_corrections_are_refused(screened):
    recruiter, _, people = screened
    resume = recruiter.get(f"/candidates/{people['Omar Haddad']}")["resumes"][0]["id"]
    data = recruiter.get(f"/resumes/{resume}/data")["data"]
    data["experience"][0]["start"] = "last year"
    error = recruiter.call("PUT", f"/resumes/{resume}/data", 422, json=data)
    assert "fields" in error


def test_stages_change_only_by_hand(screened):
    recruiter, job, people = screened
    recruiter.post(f"/screening/jobs/{job['id']}/run", json={})
    assert {p["status"] for p in recruiter.get(f"/jobs/{job['id']}/pipeline")} == {"resume_uploaded"}
    path = f"/candidates/{people['Amara Okafor']}/applications/{job['id']}"
    for stage in ("under_review", "shortlisted", "interview_scheduled", "selected", "on_hold", "rejected", "new_application"):
        assert recruiter.call("PUT", path, json={"status": stage, "note": f"to {stage}"})["status"] == stage
    recruiter.call("PUT", path, 422, json={"status": "hired"})
    events = recruiter.get(f"/candidates/{people['Amara Okafor']}/history")
    moves = [(e["from_status"], e["to_status"]) for e in events if e["event"] == "status_changed"]
    assert ("shortlisted", "interview_scheduled") in moves and events[0]["note"] == "to new_application"


def test_skill_gap(screened):
    recruiter, job, people = screened
    gap = recruiter.get(f"/skill-gap?candidate_id={people['Hannah Schmidt']}&job_id={job['id']}")
    assert {m["name"] for m in gap["missing_required"]} == set(job["required_skills"])
    assert gap["coverage"]["required"] == 0 and gap["recommended"] and gap["additional"]
    full = recruiter.get(f"/skill-gap?candidate_id={people['Amara Okafor']}&job_id={job['id']}")
    assert full["coverage"]["required"] == 100 and full["missing_required"] == []


def test_multi_job_matching(screened, job_samples):
    recruiter, _, people = screened
    recruiter.post("/jobs", 201, json=job_samples["marketing"])
    result = recruiter.get(f"/matching/candidates/{people['Hannah Schmidt']}/jobs")
    assert result["matches"][0]["title"] == job_samples["marketing"]["title"]
    assert result["departments"][0]["department"] == job_samples["marketing"]["department"]


def test_semantic_search_finds_by_meaning(screened):
    recruiter, _, _ = screened
    found = recruiter.get("/matching/search?q=growing organic website traffic")["results"]
    assert found[0]["name"] == "Hannah Schmidt" and found[0]["passages"]


def test_comparison(screened):
    recruiter, job, people = screened
    ids = [people["Amara Okafor"], people["Omar Haddad"]]
    saved = recruiter.post("/comparisons", 201, json={"candidate_ids": ids, "job_id": job["id"]})
    assert [c["name"] for c in saved["candidates"]] == ["Amara Okafor", "Omar Haddad"]
    assert saved["skill_matrix"][0]["required"] and saved["candidates"][0]["match"]["overall_score"] > 0
    assert len(recruiter.get("/comparisons")) == 1
    recruiter.post("/comparisons", 422, json={"candidate_ids": ids[:1]})
    recruiter.post("/comparisons", 400, json={"candidate_ids": [ids[0], ids[0]]})
    assert recruiter.get(f"/comparisons/{saved['id']}")["candidates"] == saved["candidates"]
    other = recruiter.post("/comparisons", 201, json={"candidate_ids": ids[::-1], "name": "Second look"})
    recruiter.call("DELETE", f"/comparisons/{other['id']}")
    assert [c["id"] for c in recruiter.get("/comparisons")] == [saved["id"]]
    recruiter.call("DELETE", f"/candidates/{ids[0]}")
    recruiter.get(f"/comparisons/{saved['id']}", 404)


def test_interview_questions_are_saved_and_replaced_by_category(screened):
    recruiter, job, people = screened
    pair = {"candidate_id": people["Amara Okafor"], "job_id": job["id"]}
    first = recruiter.post("/interview-questions", json=pair)["questions"]
    again = recruiter.post("/interview-questions", json={**pair, "categories": ["hr"]})["questions"]
    keep = {q["id"] for q in first if q["category"] != "hr"}
    assert keep <= {q["id"] for q in again} and len(first) == len(again)
    recruiter.call("DELETE", f"/interview-questions/{first[0]['id']}")
    assert len(recruiter.get("/interview-questions", params=pair)["questions"]) == len(first) - 1


def test_improvement_is_a_separate_draft(screened):
    recruiter, job, people = screened
    resume = recruiter.get(f"/candidates/{people['Omar Haddad']}")["resumes"][0]["id"]
    before = _scores(recruiter, job["id"])
    result = recruiter.post(f"/improvement/resumes/{resume}", json={"job_id": job["id"]})["result"]
    recruiter.post(f"/improvement/resumes/{resume}/apply", 400, json={})
    recruiter.post(f"/improvement/resumes/{resume}/apply", 400, json={
        "bullets": [{"index": 0, "text": f"Did a thing {result['placeholder']}"}]})
    saved = recruiter.post(f"/improvement/resumes/{resume}/apply", 201, json={
        "summary": "A clearer summary.", "bullets": [{"index": 0, "text": "Ran the first thing."}]})
    assert _scores(recruiter, job["id"]) == before
    assert recruiter.get(f"/resumes/{resume}/data")["version_kind"] == "parsed"
    file = recruiter.get(f"/resumes/{resume}/versions/{saved['version_id']}/docx")
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(file.content)).paragraphs)
    assert "A clearer summary." in text and "Ran the first thing." in text and "Omar Haddad" in text


def test_candidate_can_be_added_by_hand_and_to_another_job(screened, job_samples):
    recruiter, job, people = screened
    made = recruiter.post("/candidates", 201, json={"full_name": "Walk In", "job_id": job["id"]})
    assert made["applications"][0]["status"] == "new_application" and made["resumes"] == []
    assert recruiter.get(f"/screening/jobs/{job['id']}/ranking")["unscored"] == 1
    second = recruiter.post("/jobs", 201, json=job_samples["marketing"])
    both = recruiter.post(f"/candidates/{people['Hannah Schmidt']}/applications/{second['id']}", 201)
    assert len(both["applications"]) == 2 and all(a["score"] is not None for a in both["applications"])
    recruiter.call("DELETE", f"/candidates/{people['Hannah Schmidt']}/applications/{job['id']}")
    assert len(recruiter.get(f"/candidates/{people['Hannah Schmidt']}")["applications"]) == 1


def test_candidate_search_and_filters(screened):
    recruiter, job, _ = screened

    def names(**params):
        return {c["name"] for c in recruiter.get("/candidates", params=params)["items"]}

    assert names(skills=["Python", "PostgreSQL"]) >= {"Amara Okafor"}
    assert names(skills=["postgres"]) == names(skills=["PostgreSQL"])
    assert names(q="hannah") == {"Hannah Schmidt"}
    assert names(q="%") == set()  # wildcards are treated as text
    assert names(status="selected") == set() and len(names(job_id=job["id"])) == 3
    assert names(min_years=60) == set()


def test_a_pasted_advert_suggests_the_job_fields_and_saves_nothing(recruiter, applicant):
    text = ("Backend Developer\nRequirements:\n- 3+ years of experience with Python\n- PostgreSQL\n"
            "Nice to have:\n- Docker\nWe need a coding ninja.")
    draft = recruiter.post("/jobs/read-advert", json={"text": text})
    assert (draft["title"], draft["min_years"], draft["required_skills"]) == ("Backend Developer", 3, ["Python", "PostgreSQL"])
    assert draft["preferred_skills"] == ["Docker"] and draft["language_notes"][0]["term"] == "ninja"
    assert recruiter.get("/jobs")["total"] == 0
    recruiter.post("/jobs/read-advert", 422, json={"text": "too short"})
    applicant.post("/jobs/read-advert", 403, json={"text": text})


def test_jobs_crud_and_validation(recruiter, job_samples):
    job = recruiter.post("/jobs", 201, json=job_samples["data"])
    assert job["required_skills"] == sorted(job_samples["data"]["required_skills"])
    recruiter.post("/jobs", 422, json={**job_samples["data"], "title": " "})
    recruiter.post("/jobs", 422, json={**job_samples["data"], "min_years": 5, "max_years": 2})
    for status in ("paused", "closed", "draft", "open"):
        assert recruiter.call("PATCH", f"/jobs/{job['id']}/status", json={"status": status})["status"] == status
    assert recruiter.get("/jobs", params={"q": "analyst"})["total"] == 1
    assert recruiter.get("/jobs", params={"status": "closed"})["total"] == 0
    recruiter.post(f"/screening/jobs/{job['id']}/run", 409, json={})
    recruiter.call("DELETE", f"/jobs/{job['id']}")
    recruiter.get(f"/jobs/{job['id']}", 404)


def test_deleting_a_job_keeps_candidates(screened):
    recruiter, job, people = screened
    recruiter.call("DELETE", f"/jobs/{job['id']}")
    assert recruiter.get("/candidates")["total"] == len(people)


def test_candidate_portal(applicant):
    assert applicant.get("/me/profile")["resume_id"] is None
    applicant.upload("resumes/priya_nair.pdf")
    profile = applicant.get("/me/profile")
    assert profile["data"]["skills"] and profile["full_name"] == "Casey Candidate"  # what they typed is kept
    advert = "Frontend Developer\nBuild accessible interfaces in React and TypeScript\n3+ years of experience with JavaScript"
    body = {"job_title": "Frontend Developer", "job_text": advert}
    result = applicant.post(f"/analysis/resumes/{profile['resume_id']}", json=body)["result"]
    assert result["match"]["overall_score"] > 40 and result["recommendations"]
    assert applicant.post(f"/improvement/resumes/{profile['resume_id']}", json=body)["result"]["bullets"]
    assert applicant.call("PATCH", "/me/profile", json={"location": "Leeds"})["location"] == "Leeds"
    applicant.upload("resumes/daniel_reyes.docx")
    assert applicant.get("/me/profile")["resumes"] == 2


@pytest.mark.parametrize("path", ["/nlp/preprocess", "/nlp/extract-skills"])
def test_nlp_tools(recruiter, path):
    assert recruiter.post(path, json={"text": "Built APIs in Python and k8s"})
    recruiter.post(path, 422, json={"text": ""})


def test_similarity_tool(recruiter):
    near = recruiter.post("/nlp/similarity", json={"a": "Python API developer", "b": "Built APIs with Python"})
    far = recruiter.post("/nlp/similarity", json={"a": "Python API developer", "b": "Pastry chef"})
    assert near["tfidf_cosine"] > far["tfidf_cosine"] and near["semantic_cosine"] > far["semantic_cosine"]
    assert recruiter.get("/nlp/skills?q=k8s")[0]["name"] == "Kubernetes"
