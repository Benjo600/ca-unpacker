"""Local, per-conversation storage for the support chat.

The chat is part of the practice desk, so its history belongs in the same local
library as everything else and disappears with it. Messages are capped at the
same length the guard allows, and a conversation is identified by a random id
the UI holds; there is no cross-conversation query by client or month, so one
customer's chat cannot be surfaced inside another's library.
"""

from __future__ import annotations

import uuid

from apps.engine.db import SupportMessage, get_session

MAX_BODY = 4000
MAX_MESSAGES_PER_CONVERSATION = 200


def new_conversation_id() -> str:
    return uuid.uuid4().hex


def _clean_id(conversation_id: str) -> str:
    value = str(conversation_id or "").strip()
    if not value or len(value) > 64:
        raise ValueError("invalid conversation id")
    if not all(char.isalnum() or char in "-_" for char in value):
        raise ValueError("invalid conversation id")
    return value


def save_message(
    conversation_id: str,
    role: str,
    body: str,
    *,
    topic: str | None = None,
    source: str | None = None,
) -> dict:
    """Append one message. Returns it as the UI payload shape."""
    conversation = _clean_id(conversation_id)
    kind = "assistant" if str(role) == "assistant" else "user"
    text = str(body or "").strip()[:MAX_BODY]
    if not text:
        raise ValueError("empty message")
    session = get_session()
    try:
        row = SupportMessage(
            conversation_id=conversation,
            role=kind,
            body=text,
            topic=(str(topic)[:80] if topic else None),
            source=(str(source)[:20] if source else None),
        )
        session.add(row)
        session.commit()
        return _payload(row)
    finally:
        session.close()


def recent_messages(conversation_id: str, limit: int = 40) -> list[dict]:
    """The newest ``limit`` messages, oldest first."""
    conversation = _clean_id(conversation_id)
    session = get_session()
    try:
        rows = (
            session.query(SupportMessage)
            .filter(SupportMessage.conversation_id == conversation)
            .order_by(SupportMessage.id.desc())
            .limit(max(1, min(int(limit or 40), MAX_MESSAGES_PER_CONVERSATION)))
            .all()
        )
        return [_payload(row) for row in reversed(rows)]
    finally:
        session.close()


def history_for_model(conversation_id: str, limit: int = 6) -> list[dict]:
    """Only what a model needs: role and text, newest last."""
    return [
        {"role": item["role"], "text": item["text"], "topic": item.get("topic")}
        for item in recent_messages(conversation_id, limit=limit)
    ]


def clear_conversation(conversation_id: str) -> int:
    conversation = _clean_id(conversation_id)
    session = get_session()
    try:
        deleted = (
            session.query(SupportMessage)
            .filter(SupportMessage.conversation_id == conversation)
            .delete(synchronize_session=False)
        )
        session.commit()
        return int(deleted or 0)
    finally:
        session.close()


def _payload(row: SupportMessage) -> dict:
    return {
        "id": row.id,
        "conversation_id": row.conversation_id,
        "role": row.role,
        "text": row.body,
        "topic": row.topic or "",
        "source": row.source or "",
        "created_at": row.created_at.isoformat() if row.created_at else "",
    }
