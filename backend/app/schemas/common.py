import uuid
from datetime import datetime
from typing import Annotated, TypeVar

from pydantic import BaseModel, ConfigDict, StringConstraints

T = TypeVar("T")
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
OptionalLine = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class Message(BaseModel):
    message: str


class Ref(ORM):
    id: uuid.UUID
    title: str


class ActivityOut(BaseModel):
    id: uuid.UUID
    action: str
    actor: str | None
    entity_type: str | None
    entity_id: uuid.UUID | None
    entity_label: str | None
    details: dict
    created_at: datetime
