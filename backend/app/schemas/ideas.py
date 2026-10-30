"""Схемы запросов домена «Идеи и голосования» (ФАЗА 6)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

IdeaStatus = Literal['open', 'voting', 'accepted', 'rejected']


class IdeaCreate(BaseModel):
    """Предложение идеи (idea.create)."""

    title: str = Field(min_length=1, max_length=150)
    description: str | None = None
    status: IdeaStatus = 'voting'
    voting_deadline: datetime | None = None


class VoteRequest(BaseModel):
    """Голос по идее (vote.cast): 1 — за, -1 — против."""

    value: Literal[1, -1]


class IdeaStatusUpdate(BaseModel):
    """Смена статуса идеи (project.create — матрица прав ТЗ не содержит idea.manage)."""

    status: IdeaStatus
