"""Accounts, sessions and single-use tokens."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Text, cast, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Forbidden, RateLimited, Unauthorized
from app.core.rate_limit import window
from app.core.security import hash_password, hash_token, new_opaque_token, password_problem, verify_password
from app.models import (
    AssistantConversation,
    AssistantMessage,
    AuthToken,
    Candidate,
    CandidateComparison,
    Recruiter,
    RefreshSession,
    Resume,
    Role,
    User,
)
from app.models.enums import RoleName, TokenPurpose
from app.services import audit, mailer, platform, storage

FAILED_SIGN_INS = (20, 900)  # per account, in seconds


def now() -> datetime:
    return datetime.now(UTC)


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))


def _role(db: Session, name: str) -> Role:
    return db.scalars(select(Role).where(Role.name == name)).one()


def create_user(db: Session, *, email: str, password: str, full_name: str, role: str,
                company: str | None = None, verified: bool = False) -> User:
    problem = password_problem(password)
    if problem:
        raise AppError(problem, code="weak_password", fields={"password": problem})
    if find_by_email(db, email):
        raise Conflict("An account with this email address already exists.",
                       fields={"email": "Already registered"})
    user = User(email=email.strip().lower(), password_hash=hash_password(password),
                full_name=full_name.strip(), role=_role(db, role),
                email_verified_at=now() if verified else None)
    if role == RoleName.RECRUITER:
        user.recruiter = Recruiter(company=company, preferences={})
    db.add(user)
    db.flush()
    if role == RoleName.CANDIDATE:
        db.add(Candidate(owner_id=user.id, is_self=True, full_name=user.full_name, email=user.email))
    return user


def register(db: Session, *, email: str, password: str, full_name: str, role: str,
             company: str | None, ip: str | None) -> User:
    if not platform.load(db).registration_open:
        raise Forbidden("Registration is closed. Ask an administrator for an account.")
    user = create_user(db, email=email, password=password, full_name=full_name, role=role, company=company)
    audit.record(db, "account.registered", actor_id=user.id, entity_type="user", entity_id=user.id,
                 label=user.full_name, ip=ip, role=role)
    send_verification(db, user)
    return user


def authenticate(db: Session, email: str, password: str, ip: str | None) -> User:
    # Counted per account as well as per address: guesses can come from many addresses. Unknown accounts
    # are counted too, so the answer does not reveal which ones exist.
    limited, account = get_settings().rate_limit_enabled, f"failed:{hash_token(email.strip().lower())}"
    if limited and window.full(account, *FAILED_SIGN_INS):
        raise RateLimited("Too many failed attempts for this account. Wait 15 minutes, or reset the password.")
    user = find_by_email(db, email)
    valid = verify_password(password, user.password_hash if user else None)
    if not user or not valid:
        if limited:
            window.hit(account, *FAILED_SIGN_INS)
        audit.record(db, "auth.failed", actor_id=user.id if user else None, ip=ip)
        db.commit()
        raise Unauthorized("The email address or password is incorrect.", code="invalid_credentials")
    if not user.is_active:
        raise Forbidden("This account has been deactivated. Contact an administrator.")
    if get_settings().require_email_verification and not user.email_verified_at:
        raise Forbidden("Confirm your email address first. Check your inbox for the link.",
                        code="email_not_verified")
    audit.record(db, "auth.signed_in", actor_id=user.id, ip=ip)
    return user


# --- Refresh sessions --------------------------------------------------------------------------


def open_session(db: Session, user: User, user_agent: str | None, ip: str | None) -> str:
    user.last_login_at = now()
    token = new_opaque_token()
    db.add(RefreshSession(user_id=user.id, token_hash=hash_token(token), ip=ip,
                          user_agent=(user_agent or "")[:255] or None,
                          expires_at=now() + timedelta(days=get_settings().refresh_token_days)))
    return token


def rotate_session(db: Session, token: str) -> tuple[User, str]:
    """Exchange a refresh token for a new one. Replaying an old token ends the session."""
    digest = hash_token(token)
    session = db.scalar(
        select(RefreshSession)
        .where(or_(RefreshSession.token_hash == digest, RefreshSession.previous_hash == digest))
        .with_for_update())
    expired = Unauthorized("Your session has ended. Please sign in again.", code="session_expired")
    if session is None or session.revoked_at or session.expires_at <= now():
        raise expired
    if session.token_hash != digest:
        # Two tabs may refresh at the same moment; anything later is treated as theft.
        if now() - session.last_used_at > timedelta(seconds=30):
            session.revoked_at = now()
            audit.record(db, "auth.token_reuse", actor_id=session.user_id, ip=session.ip)
            db.commit()
        raise expired
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise expired
    fresh = new_opaque_token()
    session.previous_hash, session.token_hash = digest, hash_token(fresh)
    session.last_used_at = now()
    return user, fresh


def close_session(db: Session, token: str) -> None:
    db.execute(update(RefreshSession).where(RefreshSession.token_hash == hash_token(token))
               .values(revoked_at=now()))


def revoke_all_sessions(db: Session, user: User) -> None:
    db.execute(update(RefreshSession)
               .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
               .values(revoked_at=now()))
    user.token_version += 1


# --- Single-use tokens -------------------------------------------------------------------------


def _issue_token(db: Session, user: User, purpose: TokenPurpose, lifetime: timedelta) -> str:
    db.execute(update(AuthToken)
               .where(AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None))
               .values(used_at=now()))
    token = new_opaque_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token),
                     expires_at=now() + lifetime))
    return token


def _redeem_token(db: Session, token: str, purpose: TokenPurpose) -> User:
    row = db.scalar(select(AuthToken).where(
        AuthToken.token_hash == hash_token(token), AuthToken.purpose == purpose).with_for_update())
    if row is None or row.used_at or row.expires_at <= now():
        raise AppError("This link is invalid or has expired. Request a new one.", code="invalid_token")
    row.used_at = now()
    return db.get(User, row.user_id)


def send_verification(db: Session, user: User) -> None:
    token = _issue_token(db, user, TokenPurpose.VERIFY_EMAIL,
                         timedelta(hours=get_settings().email_verification_hours))
    mailer.send_verification(user.email, user.full_name, token)


def verify_email(db: Session, token: str) -> User:
    user = _redeem_token(db, token, TokenPurpose.VERIFY_EMAIL)
    user.email_verified_at = user.email_verified_at or now()
    return user


def request_password_reset(db: Session, email: str, ip: str | None) -> None:
    """Silent when the address is unknown, so it cannot be used to discover accounts."""
    user = find_by_email(db, email)
    if user and user.is_active:
        token = _issue_token(db, user, TokenPurpose.RESET_PASSWORD,
                             timedelta(minutes=get_settings().password_reset_minutes))
        audit.record(db, "auth.reset_requested", actor_id=user.id, ip=ip)
        mailer.send_password_reset(user.email, user.full_name, token)


def set_password(db: Session, user: User, password: str) -> None:
    problem = password_problem(password)
    if problem:
        raise AppError(problem, code="weak_password", fields={"password": problem})
    user.password_hash = hash_password(password)
    revoke_all_sessions(db, user)


def reset_password(db: Session, token: str, password: str, ip: str | None) -> None:
    problem = password_problem(password)  # before the token is spent
    if problem:
        raise AppError(problem, code="weak_password", fields={"password": problem})
    user = _redeem_token(db, token, TokenPurpose.RESET_PASSWORD)
    set_password(db, user, password)
    audit.record(db, "auth.password_reset", actor_id=user.id, ip=ip)


# --- Deletion and bootstrap --------------------------------------------------------------------


def delete_user(db: Session, user: User) -> list[str]:
    """Delete an account with everything it owns. Returns storage keys to remove after commit."""
    if user.is_admin:
        others = db.scalar(select(func.count()).select_from(User).join(Role).where(
            Role.name == RoleName.ADMIN, User.is_active, User.id != user.id))
        if not others:
            raise Conflict("The last administrator account cannot be deleted.")
    keys = list(db.scalars(select(Resume.storage_key).where(Resume.owner_id == user.id)))
    for candidate_id in db.scalars(select(Candidate.id).where(Candidate.owner_id == user.id)):
        audit.forget_entity(db, "candidate", candidate_id)
    audit.forget_entity(db, "user", user.id)
    db.delete(user)
    return keys


def delete_candidate(db: Session, candidate: Candidate) -> list[str]:
    """Erase a candidate everywhere, also where only the name is kept. Returns storage keys to remove after commit."""
    keys = [r.storage_key for r in candidate.resumes]
    audit.forget_entity(db, "candidate", candidate.id)
    db.execute(delete(CandidateComparison).where(CandidateComparison.members.any(Candidate.id == candidate.id)))
    # Answers carry the ids of the people they are about. A full name also finds questions without an answer.
    mentions = [cast(AssistantMessage.payload, Text).contains(str(candidate.id))]
    if candidate.full_name and " " in candidate.full_name.strip():
        mentions.append(AssistantMessage.content.icontains(candidate.full_name, autoescape=True))
    db.execute(delete(AssistantConversation).where(
        AssistantConversation.user_id == candidate.owner_id,
        AssistantConversation.id.in_(select(AssistantMessage.conversation_id).where(or_(*mentions)))))
    db.delete(candidate)
    db.flush()
    return keys


def remove_files(keys: list[str]) -> None:
    for key in keys:
        storage.delete(key)


def ensure_first_admin(db: Session) -> str:
    settings = get_settings()
    if not settings.first_admin_email or not settings.first_admin_password:
        return "Set FIRST_ADMIN_EMAIL and FIRST_ADMIN_PASSWORD to create an admin."
    if find_by_email(db, settings.first_admin_email):
        return "The admin account already exists."
    create_user(db, email=settings.first_admin_email, password=settings.first_admin_password,
                full_name="Administrator", role=RoleName.ADMIN, verified=True)
    return f"Created admin {settings.first_admin_email}"


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)
