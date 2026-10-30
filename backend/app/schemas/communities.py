"""Схемы запросов домена «Сообщества и участники» (ФАЗА 4)."""

from typing import Literal

from pydantic import BaseModel, Field


class CommunityCreate(BaseModel):
    """Создание сообщества: slug — только латиница в нижнем регистре, цифры и дефис."""

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=60, pattern=r'^[a-z0-9-]+$')
    description: str | None = None
    visibility: Literal['public', 'private'] = 'private'
    join_policy: Literal['open', 'request', 'invite'] = 'request'


class CommunityUpdate(BaseModel):
    """Частичное обновление параметров сообщества (community.manage)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=60, pattern=r'^[a-z0-9-]+$')
    description: str | None = None
    visibility: Literal['public', 'private'] | None = None
    join_policy: Literal['open', 'request', 'invite'] | None = None


class CommunityJoinBody(BaseModel):
    """Тело заявки на вступление (учитывается для join_policy = request)."""

    message: str | None = Field(default=None, max_length=500)


class RoleAssignRequest(BaseModel):
    """Назначение роли участнику сообщества (roles.assign)."""

    role_code: str = Field(min_length=1, max_length=30)
