import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai import assistant
from app.api.deps import DB, RecruiterUser
from app.core.errors import NotFound
from app.core.rate_limit import rate_limit
from app.models import AssistantConversation, AssistantMessage
from app.schemas.common import Message

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    conversation_id: uuid.UUID | None = None


def _conversation(db, conversation_id, user) -> AssistantConversation:
    found = db.get(AssistantConversation, conversation_id)
    if found is None or found.user_id != user.id:
        raise NotFound("Conversation not found.")
    return found


def _message_out(m: AssistantMessage) -> dict:
    return {"id": m.id, "author": m.author, "content": m.content, "payload": m.payload, "created_at": m.created_at}


@router.post("/ask", dependencies=[Depends(rate_limit("assistant", 40, 60))])
def ask(body: AskIn, user: RecruiterUser, db: DB):
    """Ask about your jobs, candidates and screening results. Answers come from your own records."""
    question = body.question.strip()
    if body.conversation_id:
        conversation = _conversation(db, body.conversation_id, user)
    else:
        conversation = AssistantConversation(user_id=user.id, title=question[:120])
        db.add(conversation)
        db.flush()
    context = next((m.payload for m in reversed(conversation.messages)
                    if m.author == "assistant" and m.payload and (m.payload.get("job_id") or m.payload.get("candidate_ids"))), None)
    asked = AssistantMessage(conversation_id=conversation.id, author="user", content=question,
                             created_at=datetime.now(UTC))
    db.add(asked)
    result = assistant.answer(db, user, question, context)
    reply = AssistantMessage(conversation_id=conversation.id, author="assistant", content=result.text,
                             payload=result.payload(), created_at=datetime.now(UTC))
    db.add(reply)
    conversation.updated_at = datetime.now(UTC)
    db.commit()
    return {"conversation_id": conversation.id, "title": conversation.title, "question": _message_out(asked),
            "answer": _message_out(reply)}


@router.get("/conversations")
def conversations(user: RecruiterUser, db: DB):
    """Your conversations."""
    rows = db.scalars(select(AssistantConversation).where(AssistantConversation.user_id == user.id)
                      .order_by(AssistantConversation.updated_at.desc()).limit(50))
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: uuid.UUID, user: RecruiterUser, db: DB):
    """One conversation with its messages."""
    found = _conversation(db, conversation_id, user)
    return {"id": found.id, "title": found.title, "messages": [_message_out(m) for m in found.messages]}


@router.delete("/conversations/{conversation_id}", response_model=Message)
def delete_conversation(conversation_id: uuid.UUID, user: RecruiterUser, db: DB):
    """Delete a conversation."""
    db.delete(_conversation(db, conversation_id, user))
    db.commit()
    return Message(message="The conversation has been deleted.")
