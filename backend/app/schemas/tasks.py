"""Схемы запросов домена «Задачи и комментарии» (ФАЗА 5)."""

from datetime import date

from pydantic import BaseModel, Field

from app.db.models import TaskPriority, TaskStatus


class TaskCreate(BaseModel):
    """Создание задачи (task.create).

    Исполнитель проверяется триггером trg_tasks_check_assignee: чужак
    вызывает ошибку с русским сообщением (→ 422).
    """

    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    priority: TaskPriority = TaskPriority.medium
    status: TaskStatus = TaskStatus.todo
    assignee_id: int | None = None
    due_date: date | None = None


class TaskUpdate(BaseModel):
    """Частичное обновление задачи.

    Право: task.update_any, либо task.update_own при условии, что текущий
    пользователь — исполнитель задачи. Поле assignee_id: отсутствие поля =
    не менять, явный null = снять исполнителя.
    """

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    assignee_id: int | None = None
    due_date: date | None = None
    position: int | None = None


class CommentCreate(BaseModel):
    """Комментарий к задаче (comment.create)."""

    body: str = Field(min_length=1, max_length=5000)
