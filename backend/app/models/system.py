import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedMixin, TimestampMixin, UUIDMixin


class Notification(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_id_read_at", "user_id", "read_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(255))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ActivityLog(UUIDMixin, CreatedMixin, Base):
    """Audit trail. `entity_label` is erased when the person it names is deleted."""

    __tablename__ = "activity_logs"
    __table_args__ = (
        Index("ix_activity_logs_actor_id_created_at", "actor_id", "created_at"),
        Index("ix_activity_logs_entity_type_entity_id", "entity_type", "entity_id"),
    )

    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None]
    entity_label: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    ip: Mapped[str | None] = mapped_column(String(64))


class PlatformSetting(TimestampMixin, Base):
    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)


class AssistantConversation(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "assistant_conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(160))

    messages: Mapped[list["AssistantMessage"]] = relationship(
        cascade="all, delete-orphan", order_by="AssistantMessage.created_at"
    )


class AssistantMessage(UUIDMixin, CreatedMixin, Base):
    __tablename__ = "assistant_messages"
    __table_args__ = (CheckConstraint("author in ('user', 'assistant')", name="author"),)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"), index=True
    )
    author: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    # Structured answer: intent, table rows, links and the engine that wrote it.
    payload: Mapped[dict | None] = mapped_column(JSONB)
