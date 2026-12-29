import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.models import ActivityLog, AuthToken, RefreshSession, User
from tests.conftest import PASSWORD

NEW = "Another-password-2"


def _mail_token(address: str, word: str) -> str:
    """The newest link of the given kind sent to an address (mail goes to files in tests)."""
    from email import policy
    from email.parser import BytesParser

    for path in sorted(get_settings().outbox_dir.glob("*.eml"), key=lambda p: p.stat().st_mtime_ns, reverse=True):
        message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
        body = message.get_body(("plain",)).get_content()
        if address in message["To"] and word in body:
            return re.search(r"token=([\w-]+)", body)[1]
    raise AssertionError(f"No {word} mail for {address}")


def _register(client, email, role="recruiter", password=PASSWORD):
    return client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "New Person", "role": role})


def test_register_login_and_read_profile(client):
    created = _register(client, "New.Person@example.com")
    assert created.status_code == 201
    assert created.json()["user"]["email"] == "new.person@example.com"
    assert "password" not in created.text.lower()
    login = client.post("/api/v1/auth/login", json={"email": "NEW.PERSON@example.com", "password": PASSWORD})
    assert login.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.json()["role"] == "recruiter" and me.json()["email_verified"] is False


def test_passwords_are_hashed(recruiter, db):
    stored = db.get(User, recruiter.id).password_hash
    assert stored.startswith("$argon2") and PASSWORD not in stored


def test_nobody_can_register_as_admin(client):
    assert _register(client, "sneaky@example.com", role="admin").status_code == 422


@pytest.mark.parametrize("password", ["short1", "onlyletterslong", "1234567890123"])
def test_weak_passwords_are_refused(client, password):
    response = _register(client, "weak@example.com", password=password)
    assert response.status_code == 400 and response.json()["code"] == "weak_password"


def test_duplicate_email_is_refused(client, recruiter):
    assert _register(client, recruiter.email.upper()).status_code == 409


def test_wrong_password_and_unknown_user_look_the_same(client, recruiter):
    wrong = client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": "Wrong-password-1"})
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "Wrong-password-1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


@pytest.mark.parametrize("header", [None, "Bearer nonsense", "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."])
def test_protected_route_needs_a_valid_token(client, header):
    response = client.get("/api/v1/auth/me", headers={"Authorization": header} if header else {})
    assert response.status_code == 401


def test_refresh_cookie_is_protected_and_rotates(client, recruiter):
    login = client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD})
    cookie = login.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie
    before = client.cookies["rr_refresh"]
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert client.cookies["rr_refresh"] != before


def test_replayed_refresh_token_ends_the_session(client, recruiter, db):
    client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD})
    stolen = client.cookies["rr_refresh"]
    client.post("/api/v1/auth/refresh")
    current = client.cookies["rr_refresh"]
    db.execute(update(RefreshSession).where(RefreshSession.user_id == recruiter.id)
               .values(last_used_at=datetime.now(UTC) - timedelta(minutes=5)))
    db.commit()
    for token in (stolen, current):  # the thief is refused, and so is the session from now on
        client.cookies.clear()
        response = client.post("/api/v1/auth/refresh", headers={"Cookie": f"rr_refresh={token}"})
        assert response.status_code == 401
    assert db.scalar(select(ActivityLog).where(
        ActivityLog.actor_id == recruiter.id, ActivityLog.action == "auth.token_reuse"))


def test_logout_ends_the_session(client, recruiter):
    client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD})
    token = client.cookies["rr_refresh"]
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh", headers={"Cookie": f"rr_refresh={token}"}).status_code == 401


def test_password_reset_flow(client, recruiter, db):
    known = client.post("/api/v1/auth/forgot-password", json={"email": recruiter.email})
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.json() == unknown.json()
    token = _mail_token(recruiter.email, "reset")
    assert not db.scalar(select(AuthToken).where(AuthToken.token_hash == token)), "only a digest may be stored"
    weak = client.post("/api/v1/auth/reset-password", json={"token": token, "password": "weak"})
    assert weak.status_code == 400
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": NEW}).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": NEW}).status_code == 400
    recruiter.get("/auth/me", 401)  # old access tokens stop working
    assert client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": NEW}).status_code == 200


def test_expired_reset_link_is_refused(client, recruiter, db):
    client.post("/api/v1/auth/forgot-password", json={"email": recruiter.email})
    db.execute(update(AuthToken).where(AuthToken.user_id == recruiter.id)
               .values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    db.commit()
    token = _mail_token(recruiter.email, "reset")
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": NEW}).status_code == 400


def test_email_verification(client, db):
    _register(client, "verify.me@example.com")
    token = _mail_token("verify.me@example.com", "verify-email")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert db.scalar(select(User.email_verified_at).where(User.email == "verify.me@example.com"))


def test_change_password_needs_the_current_one_and_ends_other_sessions(client, recruiter):
    recruiter.post("/auth/change-password", 400, json={"current_password": "Wrong-one-1", "new_password": NEW})
    client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD})
    changed = recruiter.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": NEW})
    assert client.post("/api/v1/auth/refresh").status_code == 401
    recruiter.http.headers["Authorization"] = f"Bearer {changed['access_token']}"
    recruiter.get("/auth/me")


def test_deactivated_user_loses_access_at_once(admin, recruiter, client):
    admin.call("PATCH", f"/admin/users/{recruiter.id}", json={"is_active": False})
    recruiter.get("/auth/me", 401)
    login = client.post("/api/v1/auth/login", json={"email": recruiter.email, "password": PASSWORD})
    assert login.status_code == 403


def test_login_is_rate_limited(client, monkeypatch):
    from app.core import rate_limit

    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    rate_limit.window.reset()
    codes = [client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "Wrong-password-1"}).status_code
             for _ in range(12)]
    rate_limit.window.reset()
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]


def test_guessing_one_account_from_many_addresses_is_limited(recruiter, other_recruiter, db, monkeypatch):
    from app.core import rate_limit
    from app.core.errors import RateLimited, Unauthorized
    from app.services import accounts

    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    rate_limit.window.reset()
    for address in ("nobody@example.com", recruiter.email):  # unknown accounts behave the same
        for i in range(20):
            with pytest.raises(Unauthorized):
                accounts.authenticate(db, address, "Wrong-password-1", f"10.0.0.{i}")
        with pytest.raises(RateLimited):
            accounts.authenticate(db, address.upper(), PASSWORD, "10.0.1.1")
    assert accounts.authenticate(db, other_recruiter.email, PASSWORD, "10.0.1.1").id == other_recruiter.id
    rate_limit.window.reset()


def test_deleting_an_account_removes_its_data(applicant, db):
    applicant.upload("resumes/priya_nair.pdf")
    stored = list(get_settings().storage_dir.rglob("*"))
    applicant.call("DELETE", "/auth/me", 400, json={"password": "Wrong-password-1"})
    applicant.call("DELETE", "/auth/me", json={"password": PASSWORD})
    assert db.get(User, applicant.id) is None
    assert len(list(get_settings().storage_dir.rglob("*"))) < len(stored)
    applicant.get("/auth/me", 401)


def test_data_export_contains_own_records_only(applicant):
    applicant.upload("resumes/priya_nair.pdf")
    export = applicant.get("/auth/me/export")
    assert export["account"]["email"] == applicant.email
    assert export["records"][0]["resumes"][0]["filename"] == "priya_nair.pdf"
    assert "password" not in str(export).lower()
