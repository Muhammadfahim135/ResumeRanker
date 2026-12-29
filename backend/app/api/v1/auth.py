import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy import select

from app.api.deps import DB, IP, CurrentUser, user_agent
from app.core.config import get_settings
from app.core.errors import AppError, NotFound, Unauthorized
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, hash_token, verify_password
from app.models import (
    ActivityLog,
    Candidate,
    RefreshSession,
    Resume,
    User,
)
from app.schemas.account import (
    ChangePasswordIn,
    ConfirmIn,
    EmailIn,
    LoginIn,
    ProfileIn,
    RecruiterProfile,
    RegisterIn,
    ResetPasswordIn,
    SessionOut,
    TokenIn,
    TokenOut,
    UserOut,
)
from app.schemas.common import Message
from app.services import accounts, audit

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "rr_refresh"


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        COOKIE, token, max_age=settings.refresh_token_days * 86400, httponly=True,
        secure=settings.secure_cookies, samesite="strict", path=f"{settings.api_prefix}/auth")


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path=f"{get_settings().api_prefix}/auth")


def _token(user: User) -> TokenOut:
    token, lifetime = create_access_token(user.id, user.role_name, user.token_version)
    return TokenOut(access_token=token, expires_in=lifetime, user=UserOut.of(user))


@router.post("/register", response_model=TokenOut, status_code=201,
             dependencies=[Depends(rate_limit("register", 10, 3600))])
def register(body: RegisterIn, request: Request, response: Response, db: DB, ip: IP):
    """Create a recruiter or candidate account and sign in."""
    user = accounts.register(db, email=body.email, password=body.password, full_name=body.full_name,
                             role=body.role, company=body.company, ip=ip)
    if get_settings().require_email_verification:
        db.commit()
        raise AppError("Account created. Confirm your email address, then sign in.",
                       code="email_not_verified")
    refresh = accounts.open_session(db, user, user_agent(request), ip)
    db.commit()
    db.refresh(user)
    _set_cookie(response, refresh)
    return _token(user)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(rate_limit("login", 10, 60))])
def login(body: LoginIn, request: Request, response: Response, db: DB, ip: IP):
    """Sign in. Sets the refresh cookie."""
    user = accounts.authenticate(db, body.email, body.password, ip)
    refresh = accounts.open_session(db, user, user_agent(request), ip)
    db.commit()
    _set_cookie(response, refresh)
    return _token(user)


# Generous: every page load uses one, an office can share one address, and the token cannot be guessed.
@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(rate_limit("refresh", 300, 60))])
def refresh(response: Response, db: DB, rr_refresh: str | None = Cookie(None)):
    """Exchange the refresh cookie for a new access token. The refresh token is rotated."""
    if not rr_refresh:
        raise Unauthorized("Please sign in.", code="no_session")
    user, token = accounts.rotate_session(db, rr_refresh)
    db.commit()
    _set_cookie(response, token)
    return _token(user)


@router.post("/logout", response_model=Message)
def logout(response: Response, db: DB, rr_refresh: str | None = Cookie(None)):
    """End this session."""
    if rr_refresh:
        accounts.close_session(db, rr_refresh)
        db.commit()
    _clear_cookie(response)
    return Message(message="Signed out.")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    """The signed-in account."""
    return UserOut.of(user)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileIn, user: CurrentUser, db: DB):
    """Change your name, company, job title or phone."""
    user.full_name = body.full_name
    if user.recruiter:
        for field in RecruiterProfile.model_fields:
            setattr(user.recruiter, field, getattr(body, field) or None)
    audit.record(db, "account.updated", actor_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    return UserOut.of(user)


@router.post("/change-password", response_model=TokenOut,
             dependencies=[Depends(rate_limit("password", 10, 300))])
def change_password(body: ChangePasswordIn, request: Request, response: Response, user: CurrentUser,
                    db: DB, ip: IP):
    """Change the password. Every other session is signed out."""
    if not verify_password(body.current_password, user.password_hash):
        raise AppError("The current password is incorrect.", code="wrong_password",
                       fields={"current_password": "Incorrect password"})
    accounts.set_password(db, user, body.new_password)
    refresh_token = accounts.open_session(db, user, user_agent(request), ip)
    audit.record(db, "auth.password_changed", actor_id=user.id, ip=ip)
    db.commit()
    _set_cookie(response, refresh_token)
    return _token(user)


@router.post("/forgot-password", response_model=Message,
             dependencies=[Depends(rate_limit("forgot", 5, 900))])
def forgot_password(body: EmailIn, db: DB, ip: IP):
    """Send a reset link. The answer is the same whether or not the account exists."""
    accounts.request_password_reset(db, body.email, ip)
    db.commit()
    return Message(message="If an account exists for this address, a reset link is on its way.")


@router.post("/reset-password", response_model=Message,
             dependencies=[Depends(rate_limit("reset", 10, 900))])
def reset_password(body: ResetPasswordIn, db: DB, ip: IP):
    """Choose a new password with the token from the link. Signs out every session."""
    accounts.reset_password(db, body.token, body.password, ip)
    db.commit()
    return Message(message="Your password has been changed. Sign in with the new one.")


@router.post("/verify-email", response_model=Message, dependencies=[Depends(rate_limit("verify", 20, 900))])
def verify_email(body: TokenIn, db: DB):
    """Confirm the address with the token from the link."""
    accounts.verify_email(db, body.token)
    db.commit()
    return Message(message="Your email address is confirmed.")


@router.post("/resend-verification", response_model=Message,
             dependencies=[Depends(rate_limit("resend", 3, 900))])
def resend_verification(user: CurrentUser, db: DB):
    """Send the confirmation link again."""
    if user.email_verified_at:
        return Message(message="Your email address is already confirmed.")
    accounts.send_verification(db, user)
    db.commit()
    return Message(message="A new confirmation link has been sent.")


@router.get("/sessions", response_model=list[SessionOut])
def sessions(user: CurrentUser, db: DB, rr_refresh: str | None = Cookie(None)):
    """Devices where you are signed in."""
    current = hash_token(rr_refresh) if rr_refresh else None
    rows = db.scalars(select(RefreshSession).where(
        RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None),
        RefreshSession.expires_at > datetime.now(UTC)).order_by(RefreshSession.last_used_at.desc()))
    return [SessionOut(id=s.id, user_agent=s.user_agent, ip=s.ip, created_at=s.created_at,
                       last_used_at=s.last_used_at, is_current=s.token_hash == current) for s in rows]


@router.delete("/sessions/{session_id}", response_model=Message)
def revoke_session(session_id: uuid.UUID, user: CurrentUser, db: DB):
    """Sign out one device."""
    session = db.get(RefreshSession, session_id)
    if session is None or session.user_id != user.id:
        raise NotFound("Session not found.")
    session.revoked_at = datetime.now(UTC)
    db.commit()
    return Message(message="Session signed out.")


@router.get("/me/export")
def export_my_data(user: CurrentUser, db: DB):
    """Everything stored about the signed-in person, as JSON."""
    records = []
    if user.role_name == "candidate":
        for candidate in db.scalars(select(Candidate).where(Candidate.owner_id == user.id)):
            resumes = db.scalars(select(Resume).where(Resume.candidate_id == candidate.id))
            records.append({
                "profile": {c: getattr(candidate, c) for c in
                            ("full_name", "email", "phone", "location", "headline", "summary", "links")},
                "resumes": [{"filename": r.original_filename, "uploaded_at": r.created_at, "text": r.raw_text,
                             "versions": [{"kind": v.kind, "data": v.data} for v in r.versions]}
                            for r in resumes]})
    activity = db.scalars(select(ActivityLog).where(ActivityLog.actor_id == user.id)
                          .order_by(ActivityLog.created_at.desc()).limit(1000))
    return {"account": UserOut.of(user), "records": records,
            "activity": [{"action": a.action, "at": a.created_at, "ip": a.ip} for a in activity]}


@router.delete("/me", response_model=Message, dependencies=[Depends(rate_limit("delete", 5, 300))])
def delete_me(body: ConfirmIn, response: Response, user: CurrentUser, db: DB, ip: IP):
    """Permanently delete the account and everything it owns."""
    if not verify_password(body.password, user.password_hash):
        raise AppError("The password is incorrect.", code="wrong_password",
                       fields={"password": "Incorrect password"})
    keys = accounts.delete_user(db, user)
    audit.record(db, "account.deleted", actor_id=None, entity_type="user", entity_id=user.id,
                 label="Deleted user", ip=ip)
    db.commit()
    accounts.remove_files(keys)
    _clear_cookie(response)
    return Message(message="Your account and data have been deleted.")
