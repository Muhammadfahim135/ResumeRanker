"""Platform-wide settings an admin can change at runtime."""

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import PlatformSetting
from app.nlp.matching import DEFAULT_WEIGHTS


class Weights(BaseModel):
    keyword: float = Field(ge=0, le=100)
    semantic: float = Field(ge=0, le=100)
    skills: float = Field(ge=0, le=100)
    experience: float = Field(ge=0, le=100)
    education: float = Field(ge=0, le=100)

    def model_post_init(self, _context) -> None:
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("At least one weight must be greater than zero.")


class PlatformSettings(BaseModel):
    registration_open: bool = True
    default_weights: Weights = Weights(**DEFAULT_WEIGHTS)
    max_upload_mb: int = Field(10, ge=1, le=50)


def load(db: Session) -> PlatformSettings:
    row = db.get(PlatformSetting, "platform")
    defaults = {"max_upload_mb": get_settings().max_upload_mb}
    return PlatformSettings(**{**defaults, **(row.value if row else {})})


def save(db: Session, value: PlatformSettings) -> None:
    row = db.get(PlatformSetting, "platform")
    if row:
        row.value = value.model_dump()
    else:
        db.add(PlatformSetting(key="platform", value=value.model_dump()))
