"""How long the slow parts take: python -m evaluation.benchmark [--people 1000]

Uses a database of its own on the configured server, and drops it at the end. The people are the invented
resumes of `dataset.py`, repeated under new names, so the size of the data is realistic and its variety is not.
"""

import argparse
import os
import re
import secrets
import statistics
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATABASE = "resumeranker_benchmark"


def _server() -> str:
    text = (ROOT.parent / ".env").read_text(encoding="utf-8")
    return re.search(r"^DATABASE_URL=(.*)$", text, re.MULTILINE)[1].strip().rsplit("/", 1)[0]


def _row(name: str, seconds: list[float]) -> None:
    print(f"  {name:<58}{statistics.median(seconds) * 1000:>9.0f} ms   (n={len(seconds)}, slowest {max(seconds) * 1000:.0f} ms)")


def _time(call, times: int = 5) -> list[float]:
    taken = []
    for _ in range(times):
        started = time.perf_counter()
        call()
        taken.append(time.perf_counter() - started)
    return taken


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--people", type=int, default=1000)
    people = options.parse_args().people

    import psycopg

    server = _server()
    admin = server.replace("postgresql+psycopg://", "postgresql://") + "/postgres"
    scratch = tempfile.TemporaryDirectory(prefix="resumeranker-benchmark-")
    os.environ.update({"ENVIRONMENT": "test", "DATABASE_URL": f"{server}/{DATABASE}", "RATE_LIMIT_ENABLED": "false",
                       "STORAGE_DIR": f"{scratch.name}/storage", "OUTBOX_DIR": f"{scratch.name}/outbox", "AI_PROVIDER": "none"})
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(f'drop database if exists "{DATABASE}" with (force)')
        connection.execute(f'create database "{DATABASE}"')
    try:
        _measure(people)
    finally:
        from app.core.db import engine

        engine.dispose()
        with psycopg.connect(admin, autocommit=True) as connection:
            connection.execute(f'drop database if exists "{DATABASE}" with (force)')
        scratch.cleanup()


def _measure(people: int) -> None:
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from app.core.db import session_scope
    from app.main import app
    from app.models import Candidate, Job, Resume, User
    from app.models.enums import ResumeStatus, VersionKind
    from app.nlp import reader, warm_up
    from app.nlp.parser import parse_resume
    from app.services import accounts, processing, screening, skills
    from evaluation.dataset import RESUMES, as_text

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    samples = ROOT.parent / "sample_data" / "resumes"
    pdf = next(samples.glob("amara*.pdf"))
    kinds = {"application/pdf": pdf, "application/vnd.openxmlformats-officedocument.wordprocessingml.document": next(samples.glob("*.docx")),
             "scan": next(samples.glob("ethan*.pdf"))}

    print("\nReading one resume (models already loaded)")
    warm_up()  # as the server does when it starts
    parse_resume(as_text(RESUMES[0], 0))
    for kind, path in kinds.items():
        content, mime = path.read_bytes(), "application/pdf" if kind == "scan" else kind
        reader.read_file(content, mime)
        _row(f"Extract text, {path.suffix[1:].upper()}{' scan with OCR' if kind == 'scan' else ''}", _time(lambda c=content, m=mime: reader.read_file(c, m), 3))
    texts = [as_text(s, i % 3) for i, s in enumerate(RESUMES)]
    parsed = []
    _row("Find name, roles, education and skills", [_time(lambda t=t: parsed.append(parse_resume(t)), 1)[0] for t in texts])

    password = secrets.token_urlsafe(16)
    with session_scope() as db:
        skills.sync_taxonomy(db)
        user = accounts.create_user(db, email="bench@example.com", password=password, full_name="Bench", role="recruiter", verified=True)
        owner = user.id
        started = time.perf_counter()
        for i in range(people):
            data = parsed[i % len(parsed)].model_copy(update={"full_name": f"Person {i}", "email": f"p{i}@example.com"}, deep=True)
            candidate = Candidate(owner_id=owner)
            db.add(candidate)
            db.flush()
            resume = Resume(owner_id=owner, candidate_id=candidate.id, original_filename=f"{i}.txt", storage_key=uuid.uuid4().hex, content_type="text/plain",
                            size_bytes=1, sha256=uuid.uuid4().hex * 2, status=ResumeStatus.PARSED, raw_text=texts[i % len(texts)], batch_id=uuid.uuid4())
            db.add(resume)
            db.flush()
            processing.store_version(db, resume, data, VersionKind.PARSED, None)
            processing.sync_candidate(candidate, data)
        db.flush()
        print(f"\n{people} people prepared in {time.perf_counter() - started:.0f} s")

    client = TestClient(app)
    token = client.post("/api/v1/auth/login", json={"email": "bench@example.com", "password": password}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"

    def get(path: str, **query):
        response = client.get(f"/api/v1{path}", params=query)
        assert response.status_code == 200, response.text[:400]
        return response.json()

    body = {"title": "Senior Backend Engineer", "description": "Build and run the services behind our product.", "status": "open", "min_years": 4,
            "responsibilities": ["Design and build REST APIs in Python", "Improve the speed of PostgreSQL queries", "Review code and help other engineers"],
            "qualifications": ["Experience with Docker and cloud platforms"], "required_skills": ["Python", "PostgreSQL", "REST APIs", "Docker"], "preferred_skills": ["Kubernetes", "Kafka"]}
    jobs = [client.post("/api/v1/jobs", json={**body, "title": f"{body['title']} {i}"}).json()["id"] for i in range(25)]
    with session_scope() as db:
        job = db.get(Job, uuid.UUID(jobs[0]))
        ids = screening.job_candidate_ids(db, job, include_pool=True)
        owner_row = db.get(User, owner)
        print("\nScoring")
        for n in sorted({min(100, people), people}):
            started = time.perf_counter()
            screening.screen(db, job, owner_row, ids[:n])
            db.commit()
            taken = time.perf_counter() - started
            print(f"  {f'{n} people against one job':<58}{taken * 1000:>9.0f} ms   ({taken / n * 1000:.1f} ms each)")
    print("\nPages")
    ranking = f"/screening/jobs/{jobs[0]}/ranking"
    _row("Ranking, first 25", _time(lambda: get(ranking, pool=True, page_size=25)))
    _row("Ranking, filtered by skill, years and education", _time(lambda: get(ranking, pool=True, page_size=25, skill="Python", min_years=2, education="bachelor")))
    _row("Candidates, searched by name", _time(lambda: get("/candidates", q="Person 9")))
    _row("Search by meaning", _time(lambda: get("/matching/search", q="improved slow database queries")))
    _row("Dashboard", _time(lambda: get("/analytics/dashboard")))
    _row("Analytics", _time(lambda: get("/analytics/overview")))
    _row("Best of 25 jobs for one person", _time(lambda: get(f"/matching/candidates/{ids[0]}/jobs"), 3))


if __name__ == "__main__":
    main()
