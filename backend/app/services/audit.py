import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import ActivityLog, Notification


def record(db: Session, action: str, *, actor_id: uuid.UUID | None, entity_type: str | None = None,
           entity_id: uuid.UUID | None = None, label: str | None = None, ip: str | None = None,
           **details) -> None:
    """Add an audit entry to the current transaction."""
    db.add(ActivityLog(actor_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id,
                       entity_label=(label or "")[:255] or None, ip=ip, details=details))


def forget_entity(db: Session, entity_type: str, entity_id: uuid.UUID) -> None:
    """Erase a deleted person's name from the audit trail while keeping the events."""
    db.execute(update(ActivityLog)
               .where(ActivityLog.entity_type == entity_type, ActivityLog.entity_id == entity_id)
               .values(entity_label=f"Deleted {entity_type}", details={}))


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str | None = None,
           link: str | None = None) -> None:
    db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body and body[:500], link=link))
