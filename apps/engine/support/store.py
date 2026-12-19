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
    if not isinstance(conversation_id, str):
        raise ValueError("invalid conversation id")
    value = conversation_id.strip()
    if not value or len(value) > 64:
        raise ValueError("invalid conversation id")
    if not all(char.isalnum() or char in "-_" for char in value):
        raise ValueError("invalid conversation id")
    return value


def _clean_limit(limit: object, default: int = 40) -> int:
    if limit is None or limit == "" or limit is False or limit == 0:
        value = default
    else:
        try:
            value = int(limit)  # type: ignore[arg-type]
        except (TypeError, ValueError, OverflowError):
            value = default
    return max(1, min(value, MAX_MESSAGES_PER_CONVERSATION))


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
    kind = "assistant" if role == "assistant" else "user"
    if not isinstance(body, str):
        raise ValueError("empty message")
    text = body.strip()[:MAX_BODY]
    if not text:
        raise ValueError("empty message")
    session = get_session()
    try:
        row = SupportMessage(
            conversation_id=conversation,
            role=kind,
            body=text,
            topic=(topic.strip()[:80] if isinstance(topic, str) and topic.strip() else None),
            source=(source.strip()[:20] if isinstance(source, str) and source.strip() else None),
        )
        session.add(row)
        session.flush()
        # Keep the stored history bounded at write time, not only when it is
        # read.  Ordering by id keeps the newest messages for this one
        # conversation and leaves every other conversation untouched.
        newest_ids = [
            row_id
            for (row_id,) in session.query(SupportMessage.id)
            .filter(SupportMessage.conversation_id == conversation)
            .order_by(SupportMessage.id.desc())
            .limit(MAX_MESSAGES_PER_CONVERSATION)
            .all()
        ]
        if len(newest_ids) >= MAX_MESSAGES_PER_CONVERSATION:
            cutoff = newest_ids[-1]
            (
                session.query(SupportMessage)
                .filter(
                    SupportMessage.conversation_id == conversation,
                    SupportMessage.id < cutoff,
                )
                .delete(synchronize_session=False)
            )
        session.commit()
        return _payload(row)
    except Exception:
        session.rollback()
        raise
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
            .limit(_clean_limit(limit))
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
