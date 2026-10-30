"""Схемы запросов домена «События сообщества» (ФАЗА 6)."""

from datetime import datetime

from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    """Создание события (event.manage).

    Нарушение CHECK «ends_at >= starts_at» отсекается базой → 422.
    """

    title: str = Field(min_length=1, max_length=150)
    description: str | None = None
    location: str | None = Field(default=None, max_length=200)
    starts_at: datetime
    ends_at: datetime


class EventUpdate(BaseModel):
    """Частичное обновление события (event.manage)."""

    title: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    location: str | None = Field(default=None, max_length=200)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
