"""Схемы запросов домена «Проекты» (ФАЗА 5)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ProjectStatus = Literal['planned', 'active', 'on_hold', 'completed', 'archived']


class ProjectCreate(BaseModel):
    """Создание проекта (project.create).

    Нарушение CHECK «due_date >= start_date» отсекается базой → 422.
    """

    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    status: ProjectStatus = 'active'
    start_date: date | None = None
    due_date: date | None = None


class ProjectUpdate(BaseModel):
    """Частичное обновление проекта (project.create)."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    status: ProjectStatus | None = None
    start_date: date | None = None
    due_date: date | None = None
