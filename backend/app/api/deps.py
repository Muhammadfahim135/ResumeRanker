"""Shared request dependencies: the current user, role checks and ownership checks."""

import uuid
from typing import Annotated, TypeVar

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.rate_limit import client_ip
from app.core.security import decode_access_token
from app.models import User
from app.models.enums import RoleName

DB = Annotated[Session, Depends(get_db)]
IP = Annotated[str, Depends(client_ip)]
_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")
T = TypeVar("T")


def current_user(
    db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    if credentials is None:
        raise Unauthorized("Please sign in.")
    payload = decode_access_token(credentials.credentials)
    user = db.get(User, uuid.UUID(payload["sub"]))
    # The role and version come from the database, so changes apply at once.
    if user is None or not user.is_active or user.token_version != payload["ver"]:
        raise Unauthorized("Your session has ended. Please sign in again.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: RoleName):
    def dependency(user: CurrentUser) -> User:
        if user.role_name not in roles:
            raise Forbidden("Your account does not have access to this.")
        return user

    return dependency


Admin = Annotated[User, Depends(require_role(RoleName.ADMIN))]
RecruiterUser = Annotated[User, Depends(require_role(RoleName.RECRUITER))]
CandidateUser = Annotated[User, Depends(require_role(RoleName.CANDIDATE))]
Member = Annotated[User, Depends(require_role(RoleName.RECRUITER, RoleName.CANDIDATE))]


def owned[T](db: Session, model: type[T], entity_id: uuid.UUID, user: User, what: str) -> T:
    """Load a record the user owns. Someone else's record looks exactly like a missing one."""
    entity = db.get(model, entity_id)
    if entity is None or entity.owner_id != user.id:
        raise NotFound(f"{what} not found.")
    return entity


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")
