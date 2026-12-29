"""Upload checks, storage, duplicates, failures and deletion."""

import io
import uuid
import zipfile

import pytest

from app.core.config import get_settings
from app.models import Candidate, Resume
from app.services import storage
from tests.conftest import SAMPLES


def _send(person, name: str, data: bytes, status=202, **form):
    return person.post("/resumes", status, files=[("files", (name, data))], data=form)


def _one(person):
    return person.get("/resumes")["items"][0]


def test_accepts_pdf_and_docx_and_creates_candidates(recruiter):
    result = recruiter.upload("resumes/amara_okafor.pdf", "resumes/daniel_reyes.docx")
    assert result["accepted"] == 2 and result["rejected"] == 0
    batch = recruiter.get(f"/resumes/batches/{result['batch_id']}")
    assert {r["status"] for r in batch} == {"parsed"}
    assert {c["name"] for c in recruiter.get("/candidates")["items"]} == {"Amara Okafor", "Daniel Reyes"}


@pytest.mark.parametrize(("name", "data", "message"), [
    ("empty.pdf", b"", "empty"),
    ("notes.pdf", b"just some text", "not what its name says"),
    ("fake.pdf", b"MZ\x90\x00 this is a program", "not what its name says"),
    ("fake.txt", b"MZ\x90\x00 this is a program", "not what its name says"),
    ("page.html", b"<html><script>alert(1)</script></html>", "PDF, DOCX and TXT"),
])
def test_refuses_wrong_content_whatever_the_name(recruiter, name, data, message):
    result = _send(recruiter, name, data)
    assert result["accepted"] == 0 and message in result["files"][0]["error"]
    assert recruiter.get("/resumes")["total"] == 0


def test_plain_text_resume_is_read_and_downloaded_as_text(recruiter):
    text = "Zoë Example\nzoe@example.com\nSKILLS\nPython, SQL\nEXPERIENCE\nData Analyst, Acme Ltd\n2020 - 2022\n- Built reports"
    assert _send(recruiter, "zoe.txt", text.encode())["accepted"] == 1
    resume = _one(recruiter)
    assert (resume["status"], resume["candidate_name"], resume["content_type"]) == ("parsed", "Zoë Example", "text/plain")
    file = recruiter.get(f"/resumes/{resume['id']}/file", params={"disposition": "inline"})
    assert file.content == text.encode() and file.headers["x-content-type-options"] == "nosniff"


def test_long_corrected_details_fit_their_columns(recruiter):
    recruiter.upload("resumes/amara_okafor.pdf")
    resume = _one(recruiter)
    data = recruiter.get(f"/resumes/{resume['id']}/data")["data"]
    recruiter.call("PUT", f"/resumes/{resume['id']}/data", json={**data, "phone": "5" * 200, "headline": "x" * 300})
    candidate = recruiter.get(f"/candidates/{resume['candidate_id']}")
    assert len(candidate["phone"]) == 60 and len(candidate["headline"]) == 200


def test_limits_tell_what_one_upload_may_contain(recruiter, client):
    assert recruiter.get("/resumes/limits") == {"max_mb": 10, "max_files": 50}
    assert client.get("/api/v1/resumes/limits").status_code == 401


def test_a_link_too_long_to_store_does_not_break_the_ranking(recruiter, backend_job):
    job_id = backend_job["id"]
    text = f"Zoë Example\nzoe@example.com\nhttps://example.com/?u={'a' * 400}\nSKILLS\nPython, SQL\nSUMMARY\nBuilds data tools."
    recruiter.post("/resumes", 202, files=[("files", ("zoe.txt", text.encode()))], data={"job_id": job_id})
    recruiter.post(f"/screening/jobs/{job_id}/run", json={})
    assert [c["name"] for c in recruiter.get(f"/screening/jobs/{job_id}/ranking")["items"]] == ["Zoë Example"]


def test_a_zip_that_is_not_word_is_refused(recruiter):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("evil.exe", b"MZ")
    assert _send(recruiter, "resume.docx", buffer.getvalue())["accepted"] == 0


def test_one_bad_file_does_not_stop_the_others(recruiter):
    result = recruiter.upload("invalid/empty.pdf", "resumes/priya_nair.pdf", "invalid/renamed_text_file.pdf")
    assert result["accepted"] == 1 and result["rejected"] == 2


def test_size_limit(recruiter, admin):
    settings = admin.get("/admin/settings")
    admin.call("PUT", "/admin/settings", json={**settings, "max_upload_mb": 1})
    try:
        result = _send(recruiter, "big.pdf", b"%PDF-1.7\n" + b"0" * (1024 * 1024 + 1))
        assert "larger than 1 MB" in result["files"][0]["error"]
    finally:
        admin.call("PUT", "/admin/settings", json=settings)


def test_too_many_files(recruiter):
    files = [("files", (f"{i}.pdf", b"%PDF-")) for i in range(get_settings().max_files_per_upload + 1)]
    recruiter.post("/resumes", 400, files=files)


@pytest.mark.parametrize(("sample", "words"), [
    ("invalid/corrupted.pdf", ("damaged", "readable", "pages")),
    ("invalid/password_protected.pdf", ("password",)),
])
def test_unreadable_files_fail_with_a_reason(recruiter, sample, words):
    recruiter.upload(sample)
    resume = _one(recruiter)
    assert resume["status"] == "failed"
    assert any(w in resume["error"].lower() for w in words), resume["error"]
    recruiter.get(f"/resumes/{resume['id']}/data", 409)


def test_same_file_twice_is_a_duplicate(recruiter, other_recruiter):
    recruiter.upload("resumes/priya_nair.pdf")
    again = recruiter.upload("resumes/priya_nair.pdf")
    assert again["accepted"] == 0 and "Duplicate" in again["files"][0]["error"]
    assert other_recruiter.upload("resumes/priya_nair.pdf")["accepted"] == 1  # separate workspaces


def test_same_file_twice_in_one_upload(recruiter):
    assert recruiter.upload("resumes/priya_nair.pdf", "resumes/priya_nair.pdf")["accepted"] == 1


def test_same_content_in_another_file_is_a_duplicate(recruiter):
    data = (SAMPLES / "resumes/priya_nair.pdf").read_bytes()
    _send(recruiter, "a.pdf", data)
    _send(recruiter, "b.pdf", data + b"\n% saved again\n")
    failed = [r for r in recruiter.get("/resumes")["items"] if r["status"] == "failed"]
    assert len(failed) == 1 and "Duplicate" in failed[0]["error"]
    assert recruiter.get("/candidates")["total"] == 1


def test_new_resume_with_the_same_email_updates_the_candidate(recruiter):
    import docx

    recruiter.upload("resumes/amara_okafor.pdf")
    email = recruiter.get("/candidates")["items"][0]["email"]
    document = docx.Document()
    for line in ("Amara Okafor", email, "Summary", "Backend engineer who now also writes Rust.", "Skills",
                 "Python, Rust, PostgreSQL", "Experience", "Staff Engineer, Example Ltd", "Jan 2024 - Present",
                 "Built Rust services used by four teams."):
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    _send(recruiter, "new.docx", buffer.getvalue())
    people = recruiter.get("/candidates")["items"]
    assert len(people) == 1
    assert len(recruiter.get(f"/candidates/{people[0]['id']}")["resumes"]) == 2


def test_files_are_encrypted_at_rest(recruiter, db):
    if not get_settings().file_encryption_key:
        pytest.skip("FILE_ENCRYPTION_KEY is not set")
    recruiter.upload("resumes/amara_okafor.pdf")
    key = db.get(Resume, uuid.UUID(_one(recruiter)["id"])).storage_key
    raw = next(get_settings().storage_dir.rglob(key.rsplit("/", 1)[-1])).read_bytes()
    assert not raw.startswith(b"%PDF")
    assert storage.load(key) == (SAMPLES / "resumes/amara_okafor.pdf").read_bytes()


@pytest.mark.parametrize("key", ["../../.env", "..\\..\\.env", "/etc/passwd", "C:/Windows/win.ini"])
def test_storage_never_leaves_its_folder(key):
    with pytest.raises((ValueError, FileNotFoundError)):
        storage.load(key)


def test_download_returns_the_original(recruiter):
    recruiter.upload("resumes/amara_okafor.pdf")
    response = recruiter.get(f"/resumes/{_one(recruiter)['id']}/file")
    assert response.content == (SAMPLES / "resumes/amara_okafor.pdf").read_bytes()
    assert "attachment" in response.headers["content-disposition"]


def test_file_names_are_cleaned(recruiter):
    _send(recruiter, "../../etc/pass\"wd\r\nX: y.pdf", (SAMPLES / "resumes/amara_okafor.pdf").read_bytes())
    name = _one(recruiter)["filename"]
    assert not set('/\\"\r\n') & set(name)


def test_deleting_a_candidate_removes_answers_and_comparisons_about_them(screened):
    recruiter, job, people = screened
    amara, omar, hannah = (people[n] for n in ("Amara Okafor", "Omar Haddad", "Hannah Schmidt"))
    kept = recruiter.post("/assistant/ask", json={"question": "Tell me about Hannah Schmidt"})["conversation_id"]
    for question in ("Tell me about Amara", "Top candidates for the backend job"):
        recruiter.post("/assistant/ask", json={"question": question})
    recruiter.post("/comparisons", 201, json={"candidate_ids": [amara, omar], "job_id": job["id"]})
    recruiter.post("/comparisons", 201, json={"candidate_ids": [hannah, omar]})
    assert len(recruiter.get("/assistant/conversations")) == 3
    recruiter.call("DELETE", f"/candidates/{amara}")
    assert [c["id"] for c in recruiter.get("/assistant/conversations")] == [kept]
    assert [c["name"] for c in recruiter.get("/comparisons")] == ["Hannah Schmidt vs Omar Haddad"]


def test_deleting_a_candidate_removes_files_and_names(screened, db):
    recruiter, _, people = screened
    target = people["Amara Okafor"]
    key = db.query(Resume).filter_by(candidate_id=uuid.UUID(target)).one().storage_key
    recruiter.call("DELETE", f"/candidates/{target}")
    db.expire_all()
    assert db.get(Candidate, uuid.UUID(target)) is None
    with pytest.raises(FileNotFoundError):
        storage.load(key)
    recruiter.get(f"/candidates/{target}", 404)
    assert "Amara" not in str(recruiter.get("/activity?page_size=100"))


def test_reprocessing_a_resume(recruiter):
    recruiter.upload("resumes/amara_okafor.pdf")
    resume = _one(recruiter)
    again = recruiter.post(f"/resumes/{resume['id']}/reprocess", 202)
    assert again["status"] == "parsed" and again["candidate_id"] == resume["candidate_id"]
    assert recruiter.get("/candidates")["total"] == 1


def test_interrupted_work_is_picked_up_at_start(recruiter, db):
    from app.services import processing

    recruiter.upload("resumes/amara_okafor.pdf")
    resume = db.get(Resume, uuid.UUID(_one(recruiter)["id"]))
    resume.status = "processing"  # as if the server stopped half way
    db.commit()
    processing.start()
    processing._executor.shutdown(wait=True)
    processing._executor = None
    db.refresh(resume)
    assert resume.status == "parsed"
