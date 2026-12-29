"""The NLP pipeline and the scoring engine."""

import random
from datetime import date

import numpy as np
import pytest

from app.nlp.advert import advert_skills
from app.nlp.embeddings import embedder
from app.nlp.matching import (
    LISTED_SKILL_CREDIT,
    SIGNALS,
    JobMatcher,
    JobProfile,
    build_resume_profile,
    normalise_weights,
)
from app.nlp.preprocess import preprocess, trace
from app.nlp.schema import ResumeData
from app.nlp.skills import extract_skills, match_line, normalise_skill
from app.nlp.tfidf import JobVectorizer

TODAY = date(2026, 12, 1)
JOB = JobProfile(
    title="Backend Developer", description="Build APIs in Python.",
    responsibilities=("Design REST APIs in Python", "Tune PostgreSQL queries", "Deploy services with Docker"),
    qualifications=("Experience with cloud infrastructure",),
    required_skills=("Python", "PostgreSQL", "Docker"), preferred_skills=("Kubernetes",),
    min_years=3, education_level="bachelor", education_fields=("Computer Science",))


def profile(job: dict) -> JobProfile:
    return JobProfile(**{k: tuple(v) if isinstance(v, list) else v for k, v in job.items() if k in
                         ("title", "description", "responsibilities", "qualifications", "required_skills",
                          "preferred_skills", "min_years", "education_level", "education_fields")})


# --- Preprocessing and similarity ---


def test_each_preprocessing_step():
    steps = trace("• Developed APIs using Node.js &  C++ for the Teams!")
    assert "node.js" in steps["lowercased"]
    assert {"node.js", "c++"} <= set(steps["tokenized"])
    assert "the" in steps["tokenized"] and "the" not in steps["without_stopwords"]
    assert "develop" in steps["tokens"] and "team" not in steps["tokens"]


def test_synonyms_become_one_term():
    assert set(preprocess("k8s and Postgres")) == set(preprocess("Kubernetes and PostgreSQL"))


@pytest.mark.parametrize(("typed", "name"), [("k8s", "Kubernetes"), ("postgres", "PostgreSQL"), ("reactjs", "React"),
                                             ("Something Unknown", "Something Unknown")])
def test_skill_names(typed, name):
    assert normalise_skill(typed) == name


@pytest.mark.parametrize("line", ["Go to market plans", "The rest of the team", "Excel at what you do"])
def test_ambiguous_words_are_not_skills(line):
    assert not {"Go", "REST APIs"} & {n for n, _ in match_line(line, in_skill_section=False)}


def test_tfidf_similarity_bounds():
    model = JobVectorizer("Python developer building APIs with PostgreSQL")
    same = model.compare("Python developer building APIs with PostgreSQL").similarity
    partial = model.compare("Python scripts and spreadsheets").similarity
    none = model.compare("Pastry chef and baker").similarity
    assert same == pytest.approx(1, abs=1e-6)
    assert same > partial > none == 0


def test_adverts_separate_required_from_preferred_skills():
    required, preferred = advert_skills("You know React and TypeScript. GraphQL is a plus.\nTake advantage of AWS daily\n"
                                        "Nice to have:\n- Docker\n- React\nRequirements:\n- Python")
    assert required == ["React", "TypeScript", "AWS", "Python"] and preferred == ["GraphQL", "Docker"]


def test_suggested_keywords_are_topics_not_filler():
    job = JobVectorizer("Join us and turn designs into fast interfaces, look after accessibility and prototyping on time")
    missing = {t["term"] for t in job.compare("Pastry chef and baker").missing}
    assert {"interface", "accessibility", "prototyping"} <= missing
    assert not missing & {"join", "turn", "fast", "look", "time"}


def test_evidence_does_not_stop_in_the_middle_of_a_sentence():
    found = extract_skills({"summary": "Engineer who builds Python services. Leads design of\nlarge systems"})
    assert found[0].evidence == "Engineer who builds Python services."


def test_tfidf_matches_a_hand_calculation():
    """The reported similarity is the cosine of the two vectors, not an adjusted number."""
    model = JobVectorizer("Python APIs PostgreSQL")
    a = model._vectorizer.transform([preprocess("Python APIs PostgreSQL")]).toarray()[0]
    b = model._vectorizer.transform([preprocess("Python and Docker APIs")]).toarray()[0]
    expected = a @ b / (np.linalg.norm(a) * np.linalg.norm(b))
    assert model.compare("Python and Docker APIs").similarity == pytest.approx(expected, abs=1e-5)


def test_embeddings_capture_meaning():
    vectors = embedder.encode(["Led a group of engineers", "Managed a software team", "Baked sourdough bread"])
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2] + 0.2


# --- Scoring ---


@pytest.fixture
def amara(parsed):
    return build_resume_profile(parsed("amara_okafor.pdf"))


def test_overall_is_the_weighted_sum_of_the_signals(amara):
    match = JobMatcher(JOB, today=TODAY).match(amara)
    assert match.overall == pytest.approx(sum(s.weight * (s.score or 0) for s in match.signals), abs=0.15)
    assert match.overall == pytest.approx(sum(s.contribution for s in match.signals), abs=0.1)
    assert sum(s.weight for s in match.signals) == pytest.approx(1, abs=1e-3)
    assert [s.key for s in match.signals] == list(SIGNALS) and all(s.explanation for s in match.signals)


def test_a_skill_used_in_the_work_counts_more_than_one_only_listed():
    def skills(*sections: str) -> ResumeData:
        return ResumeData(full_name="Ada Byron", summary="Engineer.", skills=[
            {"name": name, "sections": list(sections)} for name in ("Python", "PostgreSQL", "Docker", "Kubernetes")])

    results = {}
    for label, sections in (("listed", ["skills"]), ("shown", ["skills", "experience"]), ("typed in by a person", [])):
        match = JobMatcher(JOB, today=TODAY).match(build_resume_profile(skills(*sections)))
        results[label] = match.signal("skills")
        assert {m["name"] for m in match.matched_skills} == {"Python", "PostgreSQL", "Docker", "Kubernetes"}
        assert all(m["shown"] is (label != "listed") for m in match.matched_skills)
    assert results["shown"].score == results["typed in by a person"].score == 100
    assert results["listed"].score == pytest.approx(100 * LISTED_SKILL_CREDIT)
    assert "only" in results["listed"].explanation and "only" not in results["shown"].explanation


def test_the_same_input_always_gives_the_same_score(parsed):
    results = [JobMatcher(JOB, today=TODAY).match(build_resume_profile(parsed("omar_haddad.pdf"))).to_dict()
               for _ in range(3)]
    assert results[0] == results[1] == results[2]


def test_scores_do_not_depend_on_other_candidates_or_order(parsed):
    names = ["amara_okafor.pdf", "omar_haddad.pdf", "hannah_schmidt.pdf", "lucas_ferreira.docx"]
    matcher = JobMatcher(JOB, today=TODAY)
    alone = {n: JobMatcher(JOB, today=TODAY).match(build_resume_profile(parsed(n))).overall for n in names}
    random.Random(1).shuffle(names)  # noqa: S311
    assert {n: matcher.match(build_resume_profile(parsed(n))).overall for n in names} == alone


def test_best_candidate_differs_per_job(parsed, job_samples):
    people = {n: build_resume_profile(parsed(n)) for n in
              ("amara_okafor.pdf", "daniel_reyes.docx", "fatima_siddiqui.pdf", "hannah_schmidt.pdf")}
    best = {}
    for key, job in job_samples.items():
        matcher = JobMatcher(profile(job), today=TODAY)
        best[key] = max(people, key=lambda n: matcher.match(people[n]).overall)
    assert best == {"backend": "amara_okafor.pdf", "frontend": "daniel_reyes.docx",
                    "data": "fatima_siddiqui.pdf", "marketing": "hannah_schmidt.pdf"}


def test_name_contact_and_place_never_change_a_score(parsed):
    data = parsed("fatima_siddiqui.pdf")
    job = JobMatcher(JOB, today=TODAY)
    original = job.match(build_resume_profile(data)).to_dict()
    for name, email, place in (("John Smith", "john.smith@example.com", "London, UK"),
                               ("Nguyen Thi Mai", "mai@example.vn", "Hanoi"), (None, None, None)):
        changed = data.model_copy(deep=True, update={"full_name": name, "email": email, "location": place})
        assert job.match(build_resume_profile(changed)).overall == original["overall"], name


def test_pronouns_and_personal_details_are_removed_before_scoring():
    base = {"summary": "Engineer who builds Python APIs.", "skills": [{"name": "Python"}]}
    personal = {**base, "summary": "Engineer who builds Python APIs. Gender: Female. Date of birth: 01/02/1970. "
                                   "Marital status: Married. Nationality: Kenyan."}
    matcher = JobMatcher(JOB, today=TODAY)
    text = build_resume_profile(ResumeData(**personal)).text.lower()
    assert not {"female", "1970", "married", "kenyan"} & set(text.replace(".", " ").split())
    a, b = (matcher.match(build_resume_profile(ResumeData(**d))).overall for d in (base, personal))
    assert a == pytest.approx(b, abs=0.5)


def test_weights_change_the_result(amara, parsed):
    omar = build_resume_profile(parsed("omar_haddad.pdf"))
    only = {k: JobMatcher(JOB, {k: 100}, today=TODAY).match(omar) for k in SIGNALS}
    for key, match in only.items():
        assert match.overall == pytest.approx(match.signal(key).score, abs=0.05)
    assert len({m.overall for m in only.values()}) > 1


def test_weights_are_normalised():
    assert sum(normalise_weights({"skills": 3, "keyword": 1}).values()) == pytest.approx(1)


def test_missing_skill_lowers_and_related_skill_softens_the_score():
    def score(*names):
        data = ResumeData(skills=[{"name": n} for n in names])
        return JobMatcher(JOB, today=TODAY).match(build_resume_profile(data)).signal("skills").score

    everything, without, related = score("Python", "PostgreSQL", "Docker", "Kubernetes"), \
        score("Python", "Docker", "Kubernetes"), score("Python", "MySQL", "Docker", "Kubernetes")
    assert everything == 100 > related > without


def test_a_specific_skill_proves_the_broader_one():
    """AWS Lambda is AWS. Azure is only similar, so it earns partial credit and AWS stays missing."""
    job = JobProfile(title="Engineer", required_skills=["AWS"])

    def skills(name):
        return JobMatcher(job, today=TODAY).match(build_resume_profile(ResumeData(skills=[{"name": name}]))).signal("skills")

    proven, similar, reverse = skills("AWS Lambda"), skills("Azure"), \
        JobMatcher(JobProfile(title="Engineer", required_skills=["AWS Lambda"]), today=TODAY).match(
            build_resume_profile(ResumeData(skills=[{"name": "AWS"}]))).signal("skills")
    assert proven.score == 100 and proven.details["matched"][0]["proven_by"] == "AWS Lambda"
    assert 0 < similar.score < 100 and similar.details["missing_required"][0]["related"] == ["Azure"]
    assert reverse.score == 0  # knowing the platform does not prove the specific service


def test_unassessable_signal_is_left_out_not_scored_zero():
    job = JobProfile(title="Assistant", description="Help the office run well every day.")
    match = JobMatcher(job, today=TODAY).match(build_resume_profile(ResumeData(summary="Organised office assistant.")))
    for key in ("skills", "education"):
        assert match.signal(key).score is None and match.signal(key).weight == 0
    assert sum(s.weight for s in match.signals) == pytest.approx(1, abs=1e-3)


def test_more_experience_than_asked_is_not_penalised():
    def score(start):
        role = {"title": "Backend Developer", "company": "X", "start": start, "is_current": True,
                "highlights": ["Built Python APIs with PostgreSQL and Docker"]}
        return JobMatcher(JOB, today=TODAY).match(build_resume_profile(ResumeData(experience=[role]))).signal("experience").score

    assert score("2025-01") < score("2023-01") <= score("2000-01")


def test_works_without_the_embedding_model(amara, monkeypatch):
    monkeypatch.setattr(embedder, "_failed", True)
    match = JobMatcher(JOB, today=TODAY).match(build_resume_profile(amara.data))
    assert match.signal("semantic").score is None and match.overall > 50


def test_scan_and_missing_details_ask_for_a_manual_check(parsed):
    codes = {r["code"] for r in JobMatcher(JOB, today=TODAY).match(
        build_resume_profile(parsed("ethan_brooks_scanned.pdf"), ocr_used=True)).review_reasons}
    assert "ocr" in codes
    codes = {r["code"] for r in JobMatcher(JOB, today=TODAY).match(
        build_resume_profile(parsed("tomasz_kowalski.pdf"))).review_reasons}
    assert {"no_education", "no_contact"} <= codes
