"""Схемы запросов домена «Чат сообщества» (ФАЗА 6)."""

from pydantic import BaseModel, Field


class ChatMessageCreate(BaseModel):
    """Сообщение в чат сообщества (chat.write)."""

    body: str = Field(min_length=1, max_length=4000)
    reply_to_id: int | None = None
