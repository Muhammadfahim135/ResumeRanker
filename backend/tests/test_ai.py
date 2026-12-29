"""Writing aids: they must work without an AI service and must never add facts."""

import pytest
from pydantic import BaseModel

from app.ai import analysis, guard, improver, interview, job_writer, provider
from app.nlp.matching import JobMatcher, JobProfile, build_resume_profile
from app.nlp.schema import ResumeData


@pytest.fixture
def ethan(parsed):
    return parsed("ethan_brooks_scanned.pdf")


@pytest.fixture
def match(ethan, job_samples):
    fields = JobProfile.__dataclass_fields__
    job = JobProfile(**{k: tuple(v) if isinstance(v, list) else v for k, v in job_samples["backend"].items() if k in fields})
    return job, JobMatcher(job).match(build_resume_profile(ethan))


class FakeProvider:
    name = "fake:model"

    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def generate(self, system, prompt, schema: type[BaseModel]):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return schema.model_validate(self.reply)


@pytest.fixture
def use_provider(monkeypatch):
    def install(reply):
        fake = FakeProvider(reply)
        monkeypatch.setattr(provider, "get_provider", lambda: fake)
        return fake

    return install


def test_guard_finds_invented_facts():
    source = "Built Python APIs at Acme. Cut costs by 40%. Bachelor of Science."
    assert guard.invented_claims("Built Python APIs and cut costs by 40%.", source) == []
    for claim in ("Cut costs by 60%.", "Built Kubernetes clusters.", "Worked with Google on APIs.", "Holds a PhD in Physics."):
        assert guard.invented_claims(claim, source), claim


def test_built_in_suggestions_only_use_facts_from_the_resume(parsed):
    for name in ("ethan_brooks_scanned.pdf", "amara_okafor.pdf", "sofia_rossi.pdf", "grace_mbeki.docx"):
        data = parsed(name)
        result = improver.improve(data)
        source, years = guard.source_text(data), {str(improver.experience_years(data))}
        if result["summary"]["suggestion"]:
            assert guard.invented_claims(result["summary"]["suggestion"], source, allowed_numbers=years) == []
        for bullet in result["bullets"]:
            if bullet["suggestion"]:
                text = bullet["suggestion"].replace(improver.PLACEHOLDER, "")
                assert guard.invented_claims(text, source) == [], text


def test_weak_points_get_a_placeholder_instead_of_a_number():
    data = ResumeData(experience=[{"title": "Clerk", "highlights": ["Responsible for managing invoices"]}])
    bullet = improver.improve(data)["bullets"][0]
    assert bullet["issues"] and bullet["suggestion"].startswith("Managed invoices")
    assert improver.PLACEHOLDER in bullet["suggestion"]


def test_job_draft_assumes_no_experience_when_no_level_is_given():
    result = job_writer.generate_job(job_writer.JobBrief(title="Accountant", experience_level=None, required_skills=["Excel"]))
    assert result["description"].startswith("We are looking for an Accountant.")
    assert result["min_years"] == 0 and result["experience_expectations"] == ""
    assert not any("years" in q for q in result["required_qualifications"])


def test_summary_does_not_claim_total_years_for_single_skills(ethan):
    summary = improver.factual_summary(ethan)
    assert "years of experience. Works with" in summary and "years of experience in" not in summary


def test_analysis_covers_ten_areas_and_explains_each(ethan, match):
    result = analysis.analyse(ethan, "word " * 300, 1, match[1], "Backend")
    assert len(result["areas"]) == 10
    assert all(c["detail"] and (c["passed"] or c["advice"]) for a in result["areas"] for c in a["checks"])
    assert result["skill_coverage"] == match[1].signal("skills").score


def test_interview_questions_cover_every_category(ethan, match):
    questions, engine, _ = interview.generate_questions(ethan, *match, list(interview.CATEGORIES))
    assert engine == "built-in" and {q["category"] for q in questions} == set(interview.CATEGORIES)
    assert all(q["question"].strip() and q["based_on"] and q["evaluation_criteria"] and q["answer_guidance"] for q in questions)
    assert not any("{" in q["question"] for q in questions)
    only, _, _ = interview.generate_questions(ethan, *match, ["technical"])
    assert {q["category"] for q in only} == {"technical"}


def test_llm_questions_must_be_based_on_a_real_fact(use_provider, ethan, match):
    def question(based_on):
        return {"category": "technical", "question": "How did you do it?", "difficulty": "advanced", "based_on": based_on,
                "evaluation_criteria": ["Clear", "Specific", "Correct"], "answer_guidance": "Names the trade-offs."}

    real, invented = question("The job requires Python."), question("Led 40 engineers at Google using Kubernetes.")
    use_provider({"questions": [real, invented]})
    questions, engine, notice = interview.generate_questions(ethan, *match, ["technical"])
    assert engine == "fake:model" and [q["based_on"] for q in questions] == [real["based_on"]] and notice is None
    use_provider({"questions": [invented]})
    questions, engine, notice = interview.generate_questions(ethan, *match, ["technical"])
    assert engine == "built-in" and questions and notice


def test_job_description_uses_the_brief():
    result = job_writer.generate_job(job_writer.JobBrief(
        title="Data Engineer", experience_level="senior", required_skills=["Python", "Airflow"],
        preferred_skills=["Kafka"], education_level="bachelor"))
    text = " ".join([result["description"], *result["responsibilities"], *result["technical_requirements"],
                     *result["required_qualifications"], *result["preferred_qualifications"]])
    assert "Data Engineer" in text and "Python" in text and "Airflow" in text and "Kafka" in text
    assert result["min_years"] >= 5 and result["engine"] == "built-in"


def test_exclusive_language_is_pointed_out():
    found = job_writer.inclusive_language("We want a young rockstar who can crush it. He must be a native English speaker.")
    assert len(found) >= 3
    assert job_writer.inclusive_language("You will build APIs with a supportive team.") == []


def test_llm_failure_falls_back_to_the_built_in_engine(use_provider, ethan):
    use_provider(provider.ProviderError("the service timed out"))
    result = improver.improve(ethan)
    assert result["engine"] == "built-in" and "timed out" in result["notice"] and result["bullets"]


def test_llm_inventions_are_thrown_away(use_provider, ethan):
    use_provider({"summary": "Engineer with a PhD who led 500 people at Google using Kubernetes.",
                  "bullets": [{"index": i, "text": "Saved $9,000,000 at NASA."} for i in range(20)]})
    result = improver.improve(ethan)
    assert "Google" not in str(result) and "NASA" not in str(result) and "discarded" not in (result["notice"] or "x")
    assert "not in the resume" in result["notice"]


def test_llm_never_receives_the_name_or_contact_details(use_provider, ethan, match):
    fake = use_provider({"questions": []})
    interview.generate_questions(ethan, *match, ["technical"])
    improver_prompts = use_provider({"summary": "", "bullets": []})
    improver.improve(ethan)
    for prompt in (*fake.prompts, *improver_prompts.prompts):
        assert "Ethan" not in prompt and "Brooks" not in prompt and ethan.email not in prompt


def test_anthropic_provider_handles_refusals_and_errors(monkeypatch):
    from types import SimpleNamespace

    class Out(BaseModel):
        text: str

    claude = provider.AnthropicProvider("claude-opus-5-6", "test-key", None, 5)
    calls = []

    def reply(stop_reason, parsed=None):
        def parse(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)
        monkeypatch.setattr(claude._client.messages, "parse", parse)

    reply("end_turn", Out(text="hello"))
    assert claude.generate("system", "prompt", Out).text == "hello"
    assert calls[0]["model"] == "claude-opus-5-6" and "temperature" not in calls[0]
    for reason in ("refusal", "max_tokens"):
        reply(reason, None)
        with pytest.raises(provider.ProviderError):
            claude.generate("system", "prompt", Out)
