import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import Line, OptionalLine
from app.services.platform import Weights

Password = Field(min_length=1, max_length=128)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Password
    full_name: Line
    role: Literal["recruiter", "candidate"] = "recruiter"
    company: OptionalLine = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Password


class RecruiterProfile(BaseModel):
    company: OptionalLine = None
    job_title: OptionalLine = None
    phone: str | None = Field(None, max_length=40)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    email_verified: bool
    created_at: datetime
    last_login_at: datetime | None
    recruiter: RecruiterProfile | None = None

    @classmethod
    def of(cls, user) -> "UserOut":
        profile = user.recruiter
        return cls(
            id=user.id, email=user.email, full_name=user.full_name, role=user.role_name,
            is_active=user.is_active, email_verified=user.email_verified_at is not None,
            created_at=user.created_at, last_login_at=user.last_login_at,
            recruiter=profile and RecruiterProfile(
                company=profile.company, job_title=profile.job_title, phone=profile.phone),
        )


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


class ProfileIn(RecruiterProfile):
    full_name: Line


class ChangePasswordIn(BaseModel):
    current_password: str = Password
    new_password: str = Password


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ResetPasswordIn(TokenIn):
    password: str = Password


class ConfirmIn(BaseModel):
    password: str = Password


class SessionOut(BaseModel):
    id: uuid.UUID
    user_agent: str | None
    ip: str | None
    created_at: datetime
    last_used_at: datetime
    is_current: bool


class UserCreateIn(BaseModel):
    email: EmailStr
    password: str = Password
    full_name: Line
    role: Literal["admin", "recruiter", "candidate"]
    company: OptionalLine = None


class UserUpdateIn(BaseModel):
    full_name: Line | None = None
    is_active: bool | None = None


class Preferences(BaseModel):
    weights: Weights
    uses_platform_weights: bool = True
    auto_screen: bool = True
    notify_on_processing: bool = True
