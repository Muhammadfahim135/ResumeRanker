"""Administration: accounts, platform settings and the audit log."""

import uuid

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.api.deps import DB, IP, Admin
from app.core.errors import AppError, Conflict, NotFound
from app.models import ActivityLog, Role, User
from app.schemas.account import UserCreateIn, UserOut, UserUpdateIn
from app.schemas.common import ActivityOut, Message, Page
from app.services import accounts, audit, platform

router = APIRouter(prefix="/admin", tags=["User Management"])


@router.get("/users", response_model=Page[UserOut])
def list_users(_: Admin, db: DB, q: str = "", role: str | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    """Accounts, searched by name or email and filtered by role."""
    query = select(User).join(Role)
    if q:
        query = query.where(or_(User.email.icontains(q, autoescape=True),
                                User.full_name.icontains(q, autoescape=True)))
    if role:
        query = query.where(Role.name == role)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return Page(items=[UserOut.of(u) for u in rows.unique()], total=total, page=page, page_size=page_size)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreateIn, admin: Admin, db: DB, ip: IP):
    """Create an account with any role."""
    user = accounts.create_user(db, **body.model_dump(), verified=True)
    audit.record(db, "user.created", actor_id=admin.id, entity_type="user", entity_id=user.id,
                 label=user.full_name, ip=ip, role=body.role)
    db.commit()
    db.refresh(user)
    return UserOut.of(user)


def _target(db, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdateIn, admin: Admin, db: DB, ip: IP):
    """Change the name, or deactivate and activate an account. Deactivating signs the person out."""
    user = _target(db, user_id)
    if body.is_active is False and user.id == admin.id:
        raise AppError("You cannot deactivate your own account.")
    if body.full_name:
        user.full_name = body.full_name
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        if not body.is_active:
            accounts.revoke_all_sessions(db, user)
        audit.record(db, "user.activated" if body.is_active else "user.deactivated", actor_id=admin.id,
                     entity_type="user", entity_id=user.id, label=user.full_name, ip=ip)
    db.commit()
    return UserOut.of(user)


@router.post("/users/{user_id}/send-reset", response_model=Message)
def send_reset(user_id: uuid.UUID, _: Admin, db: DB, ip: IP):
    """Send this person a password reset link."""
    user = _target(db, user_id)
    if not user.is_active:
        raise Conflict("Activate the account before sending a reset link.")
    accounts.request_password_reset(db, user.email, ip)
    db.commit()
    return Message(message=f"A reset link was sent to {user.email}.")


@router.delete("/users/{user_id}", response_model=Message)
def delete_user(user_id: uuid.UUID, admin: Admin, db: DB, ip: IP):
    """Delete an account with its jobs, candidates and files."""
    user = _target(db, user_id)
    if user.id == admin.id:
        raise AppError("Delete your own account from Settings.")
    keys = accounts.delete_user(db, user)
    audit.record(db, "user.deleted", actor_id=admin.id, entity_type="user", entity_id=user_id,
                 label="Deleted user", ip=ip)
    db.commit()
    accounts.remove_files(keys)
    return Message(message="The account and its data have been deleted.")


@router.get("/settings", response_model=platform.PlatformSettings)
def get_platform_settings(_: Admin, db: DB):
    """Registration, upload limit and default weights."""
    return platform.load(db)


@router.put("/settings", response_model=platform.PlatformSettings)
def save_platform_settings(body: platform.PlatformSettings, admin: Admin, db: DB, ip: IP):
    """Change the platform settings."""
    platform.save(db, body)
    audit.record(db, "platform.settings_changed", actor_id=admin.id, ip=ip)
    db.commit()
    return body


@router.get("/activity", response_model=Page[ActivityOut])
def audit_log(_: Admin, db: DB, action: str | None = None, page: int = Query(1, ge=1),
              page_size: int = Query(30, ge=1, le=100)):
    """The platform audit log. Candidate names are not shown to administrators."""
    query = select(ActivityLog, User.full_name).outerjoin(User, User.id == ActivityLog.actor_id)
    if action:
        query = query.where(ActivityLog.action.startswith(action, autoescape=True))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(ActivityLog.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page(total=total, page=page, page_size=page_size, items=[
        ActivityOut(id=log.id, action=log.action, actor=name, entity_type=log.entity_type,
                    entity_id=log.entity_id,
                    entity_label="Candidate" if log.entity_type == "candidate" else log.entity_label,
                    details=log.details if log.entity_type != "candidate" else {}, created_at=log.created_at)
        for log, name in rows])
