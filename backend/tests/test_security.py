"""Limits on requests, what the logs show, production settings, and searches across accounts."""

import io
import logging
import uuid

import numpy as np
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from pydantic import ValidationError
from sqlalchemy import text

from app.core import logs
from app.core.config import Settings
from app.core.db import engine
from app.models import Base, Candidate, Resume, ResumeChunk, User
from app.nlp.embeddings import embedder
from app.nlp.schema import ResumeData
from app.services import insights

KEY = "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE="  # not a real key
PRODUCTION = {"environment": "production", "public_app_url": "https://jobs.example.com", "file_encryption_key": KEY,
              "database_url": "postgresql://x", "secret_key": "x" * 32, "cors_origins": "https://jobs.example.com"}


def test_large_requests_are_refused(client, recruiter):
    big = b"x" * (1024 * 1024 + 1)
    assert client.post("/api/v1/auth/login", content=big).status_code == 413
    # Without a declared length the bytes are counted as they arrive.
    sent = []

    def endless():
        while len(sent) < 1000:
            sent.append(1)
            yield b" " * 65536

    response = client.post("/api/v1/auth/login", content=endless(), headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    recruiter.post("/jobs/read-advert", 413, json={"text": "x" * (1024 * 1024)})


def test_uploads_need_a_token_before_the_files_are_read(client, applicant):
    files = [("files", ("a.pdf", io.BytesIO(b"%PDF-" + b"0" * 2_000_000)))]
    refused = client.post("/api/v1/resumes", files=files)
    assert refused.status_code == 401 and refused.json()["code"] == "unauthorized"
    assert client.post("/api/v1/resumes", files=files, headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert applicant.post("/resumes", 202, files=files)["accepted"] == 1  # above 1 MB is fine with a token


def _logged(record: logging.LogRecord) -> str:
    logs._Private().filter(record)
    return logging.Formatter("%(message)s").format(record)


def test_logs_show_where_an_error_happened_but_not_the_data():
    person = " ".join(["Jane", "Secret,", "12", "Hidden", "Street"])  # tracebacks quote source code, so not one literal
    try:
        try:
            ResumeData.model_validate({"experience": person})
        except ValidationError as exc:
            raise RuntimeError(person) from exc
    except RuntimeError as exc:
        record = logging.LogRecord("x", logging.ERROR, "f", 1, "Processing failed", (), (type(exc), exc, exc.__traceback__))
    output = _logged(record)
    assert person not in output
    assert "Processing failed" in output and "RuntimeError" in output and "ValidationError" in output
    assert "test_security.py" in output


def test_access_log_leaves_out_the_query():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "f", 1, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4:5", "GET", "/api/v1/candidates?q=Jane+Secret", "1.1", 200), None)
    assert _logged(record) == '1.2.3.4:5 - "GET /api/v1/candidates HTTP/1.1" 200'


@pytest.mark.parametrize("change", [
    {"public_app_url": "http://jobs.example.com"}, {"public_app_url": "http://localhost.example.com"},
    {"file_encryption_key": ""}, {"cors_origins": "*"}])
def test_unsafe_production_settings_are_refused(change):
    assert not Settings(_env_file=None, **PRODUCTION).show_api_docs
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**PRODUCTION, **change})


def test_api_documentation_can_be_switched_on(monkeypatch):
    assert Settings(_env_file=None, **{**PRODUCTION, "api_docs": "true"}).show_api_docs
    assert Settings(_env_file=None, **{**PRODUCTION, "environment": "development", "api_docs": ""}).show_api_docs


def test_migrations_match_the_models():
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert differences == []


def test_every_foreign_key_that_cascades_has_an_index(db):
    missing = db.execute(text("""
        select c.conrelid::regclass::text, a.attname from pg_constraint c
        join pg_attribute a on a.attrelid = c.conrelid and a.attnum = c.conkey[1]
        where c.contype = 'f' and c.confrelid::regclass::text <> 'users' and not exists (
            select 1 from pg_index i where i.indrelid = c.conrelid and i.indkey[0] = c.conkey[1])""")).all()
    assert missing == []


def test_search_finds_a_small_account_next_to_a_large_one(recruiter, other_recruiter, db):
    """The vector index covers all accounts. The passages of others must not use up the search."""
    query = "ran machine learning in production"
    target = np.array(embedder.encode([query])[0])
    noise = np.random.default_rng(1)

    def add(owner, count: int, similarity: float):
        person = Candidate(owner_id=owner.id, full_name=f"Person of {owner.id}")
        db.add(person)
        db.flush()
        resume = Resume(owner_id=owner.id, candidate_id=person.id, batch_id=uuid.uuid4(), original_filename="a.pdf",
                        storage_key=uuid.uuid4().hex, content_type="application/pdf", size_bytes=1, sha256="0" * 64, status="parsed")
        db.add(resume)
        db.flush()
        for i in range(count):
            other = noise.normal(size=target.size)
            other -= (other @ target) * target
            vector = similarity * target + (1 - similarity**2) ** 0.5 * other / np.linalg.norm(other)
            db.add(ResumeChunk(resume_id=resume.id, position=i, section="experience", content="text", embedding=vector.tolist()))
        db.flush()
        return person.id

    add(other_recruiter, 400, 0.7)
    mine = add(recruiter, 3, 0.4)
    db.execute(text("set local enable_seqscan = off"))  # make the planner use the vector index
    db.execute(text("set local enable_sort = off"))
    db.execute(text("set local enable_bitmapscan = off"))
    found = insights.semantic_search(db, db.get(User, recruiter.id), query, 10)["results"]
    assert [r["candidate_id"] for r in found] == [mine]
