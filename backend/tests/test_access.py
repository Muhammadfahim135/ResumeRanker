"""Role checks and ownership: nobody reaches another person's data by guessing an id."""

import pytest

RECRUITER_ONLY = ["/jobs", "/candidates", "/comparisons", "/screening/runs", "/assistant/conversations",
                  "/analytics/dashboard", "/analytics/overview", "/preferences"]
ADMIN_ONLY = ["/admin/users", "/admin/settings", "/admin/activity", "/analytics/system"]


@pytest.mark.parametrize("path", RECRUITER_ONLY)
def test_recruiter_routes(path, client, recruiter, applicant, admin):
    assert client.get(f"/api/v1{path}").status_code == 401
    recruiter.get(path)
    applicant.get(path, 403)
    admin.get(path, 403)  # administrators see aggregates, not candidate records


@pytest.mark.parametrize("path", ADMIN_ONLY)
def test_admin_routes(path, client, recruiter, applicant, admin):
    assert client.get(f"/api/v1{path}").status_code == 401
    admin.get(path)
    recruiter.get(path, 403)
    applicant.get(path, 403)


def test_every_route_except_public_ones_needs_a_token(client):
    from app.main import app

    public = {"/api/health", "/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/refresh",
              "/api/v1/auth/logout", "/api/v1/auth/forgot-password", "/api/v1/auth/reset-password",
              "/api/v1/auth/verify-email"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in public:
            continue
        for method in methods:
            url = path
            for name in ("job_id", "candidate_id", "resume_id", "version_id", "user_id", "batch_id", "session_id",
                         "comparison_id", "conversation_id", "question_id"):
                url = url.replace(f"{{{name}}}", "00000000-0000-4000-8000-000000000000")
            assert "{" not in url, f"unknown parameter in {path}"
            response = client.request(method.upper(), url)
            assert response.status_code == 401, f"{method} {path} answered {response.status_code} without a token"
            checked += 1
    assert checked > 60


def test_other_recruiters_records_look_missing(screened, other_recruiter):
    recruiter, job, people = screened
    candidate = next(iter(people.values()))
    resume = recruiter.get(f"/candidates/{candidate}")["resumes"][0]["id"]
    body = {"candidate_ids": list(people.values())[:2], "job_id": job["id"]}
    for path in (f"/jobs/{job['id']}", f"/jobs/{job['id']}/pipeline", f"/candidates/{candidate}",
                 f"/candidates/{candidate}/history", f"/resumes/{resume}", f"/resumes/{resume}/file",
                 f"/resumes/{resume}/data", f"/resumes/{resume}/versions", f"/screening/jobs/{job['id']}/ranking",
                 f"/screening/jobs/{job['id']}/candidates/{candidate}", f"/matching/candidates/{candidate}/jobs",
                 f"/skill-gap?candidate_id={candidate}&job_id={job['id']}", f"/reports/jobs/{job['id']}/ranking",
                 f"/reports/candidates/{candidate}", f"/analytics/overview?job_id={job['id']}",
                 f"/interview-questions?candidate_id={candidate}&job_id={job['id']}"):
        other_recruiter.get(path, 404)
    other_recruiter.post("/comparisons", 404, json=body)
    other_recruiter.post(f"/analysis/resumes/{resume}", 404, json={})
    other_recruiter.call("DELETE", f"/candidates/{candidate}", 404)
    other_recruiter.call("PUT", f"/candidates/{candidate}/applications/{job['id']}", 404, json={"status": "rejected"})
    assert other_recruiter.get("/candidates")["total"] == 0
    assert other_recruiter.get("/matching/search?q=Python APIs")["results"] == []


def test_resume_versions_cannot_be_read_through_another_resume(screened, other_recruiter):
    recruiter, _, people = screened
    target = recruiter.get(f"/candidates/{next(iter(people.values()))}")["resumes"][0]["id"]
    version = recruiter.get(f"/resumes/{target}/versions")[0]["id"]
    other_recruiter.upload("resumes/priya_nair.pdf")
    own = other_recruiter.get("/resumes")["items"][0]["id"]
    other_recruiter.get(f"/resumes/{own}/versions/{version}/docx", 404)


def test_admin_audit_log_hides_candidate_names(screened, admin):
    recruiter, _, people = screened
    recruiter.call("PATCH", f"/candidates/{people['Amara Okafor']}", json={"location": "Austin, TX"})
    assert "Amara" not in str(admin.get("/admin/activity?page_size=100"))


def test_admin_manages_users(admin, client):
    made = admin.post("/admin/users", 201, json={"email": "hired@example.com", "password": "Hired-person-1",
                                                "full_name": "Hired Person", "role": "recruiter"})
    login = client.post("/api/v1/auth/login", json={"email": "hired@example.com", "password": "Hired-person-1"})
    assert login.status_code == 200
    assert admin.get("/admin/users?q=hired")["total"] == 1
    admin.call("DELETE", f"/admin/users/{made['id']}")
    assert admin.get("/admin/users?q=hired")["total"] == 0


def test_closing_registration(admin, client):
    settings = admin.get("/admin/settings")
    admin.call("PUT", "/admin/settings", json={**settings, "registration_open": False})
    try:
        response = client.post("/api/v1/auth/register", json={
            "email": "late@example.com", "password": "Late-person-1", "full_name": "Late", "role": "recruiter"})
        assert response.status_code == 403
    finally:
        admin.call("PUT", "/admin/settings", json=settings)


def test_security_headers(client):
    headers = client.get("/api/v1/auth/me").headers
    assert headers["x-content-type-options"] == "nosniff" and headers["x-frame-options"] == "DENY"
    assert headers["cache-control"] == "no-store"
