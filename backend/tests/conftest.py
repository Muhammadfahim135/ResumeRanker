"""Tests run against real PostgreSQL. Each parallel worker gets its own database, and each test
its own accounts, so tests never see each other's data."""

import os
import re
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")


def _base_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        text = (ROOT.parent / ".env").read_text(encoding="utf-8")
        url = re.search(r"^DATABASE_URL=(.*)$", text, re.MULTILINE)[1].strip()
    return url.rsplit("/", 1)[0]


# Set before the application reads its configuration.
_scratch = Path(tempfile.mkdtemp(prefix=f"resumeranker-{WORKER}-"))
DATABASE = f"resumeranker_test_{WORKER}"
os.environ.update({
    "ENVIRONMENT": "test", "DATABASE_URL": f"{_base_url()}/{DATABASE}", "STORAGE_DIR": str(_scratch / "storage"),
    "OUTBOX_DIR": str(_scratch / "outbox"), "RATE_LIMIT_ENABLED": "false", "AI_PROVIDER": "none",
    "REQUIRE_EMAIL_VERIFICATION": "false", "PUBLIC_APP_URL": "http://localhost:5173", "SMTP_HOST": "",
})

import psycopg
import pytest
from fastapi.testclient import TestClient

SAMPLES = ROOT.parent / "sample_data"
PASSWORD = "Test-password-1"


@pytest.fixture(scope="session", autouse=True)
def database():
    admin = _base_url().replace("postgresql+psycopg://", "postgresql://") + "/postgres"
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(f'drop database if exists "{DATABASE}" with (force)')
        connection.execute(f'create database "{DATABASE}"')
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    from app.core.db import engine, session_scope
    from app.services import skills

    with session_scope() as db:
        skills.sync_taxonomy(db)
    yield
    engine.dispose()
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(f'drop database if exists "{DATABASE}" with (force)')


@pytest.fixture
def db():
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


class Person:
    """A signed-in user with their own HTTP client."""

    def __init__(self, role: str = "recruiter", name: str = "Test Person"):
        from app.core.db import session_scope
        from app.main import app
        from app.services import accounts

        self.email = f"{role}-{uuid.uuid4().hex[:10]}@example.com"
        with session_scope() as db:
            self.id = accounts.create_user(db, email=self.email, password=PASSWORD, full_name=name, role=role,
                                           verified=True).id
        self.http = TestClient(app)
        response = self.http.post("/api/v1/auth/login", json={"email": self.email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        self.http.headers["Authorization"] = f"Bearer {response.json()['access_token']}"

    def call(self, method: str, path: str, status: int = 200, **kwargs):
        response = self.http.request(method, f"/api/v1{path}", **kwargs)
        assert response.status_code == status, f"{method} {path} -> {response.status_code}: {response.text[:600]}"
        return response.json() if "json" in response.headers.get("content-type", "") else response

    def get(self, path, status=200, **kwargs):
        return self.call("GET", path, status, **kwargs)

    def post(self, path, status=200, **kwargs):
        return self.call("POST", path, status, **kwargs)

    def upload(self, *names: str, job_id: str | None = None, status: int = 202, **data):
        """Upload sample resumes. Without a running worker pool they are processed before it returns."""
        files = [("files", (Path(n).name, (SAMPLES / n).read_bytes())) for n in names]
        return self.post("/resumes", status, files=files, data={**data, **({"job_id": job_id} if job_id else {})})


@pytest.fixture
def recruiter():
    return Person("recruiter", "Riley Recruiter")


@pytest.fixture
def other_recruiter():
    return Person("recruiter", "Sam Other")


@pytest.fixture
def admin():
    return Person("admin", "Alex Admin")


@pytest.fixture
def applicant():
    return Person("candidate", "Casey Candidate")


@pytest.fixture(scope="session")
def job_samples() -> dict[str, dict]:
    import json

    items = json.loads((SAMPLES / "jobs.json").read_text(encoding="utf-8"))
    return {key: next(j for j in items if word in j["title"]) for key, word in
            (("backend", "Backend"), ("frontend", "Frontend"), ("data", "Data"), ("marketing", "Marketing"))}


@pytest.fixture
def backend_job(recruiter, job_samples):
    return recruiter.post("/jobs", 201, json=job_samples["backend"])


@pytest.fixture
def screened(recruiter, backend_job):
    """A job with three processed and scored candidates: (recruiter, job, name -> candidate id)."""
    recruiter.upload("resumes/amara_okafor.pdf", "resumes/omar_haddad.pdf", "resumes/hannah_schmidt.pdf",
                     job_id=backend_job["id"])
    people = recruiter.get("/candidates")["items"]
    return recruiter, backend_job, {p["name"]: p["id"] for p in people}


@pytest.fixture
def parsed():
    """Parse a sample resume without the database."""
    from app.nlp.extraction import extract
    from app.nlp.parser import parse_resume

    def load(name: str):
        return parse_resume(extract((SAMPLES / "resumes" / name).read_bytes()).text)

    return load
