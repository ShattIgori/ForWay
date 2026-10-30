"""Схемы запросов аутентификации и личного профиля."""

from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


def check_password_strength(v: str) -> str:
    """Общие правила пароля (как при регистрации): ≥8 символов, буква и цифра."""
    if len(v) < 8:
        raise ValueError('Пароль должен содержать не менее 8 символов')
    if not any(ch.isalpha() for ch in v) or not any(ch.isdigit() for ch in v):
        raise ValueError('Пароль должен содержать хотя бы одну букву и одну цифру')
    return v


class MeUpdateRequest(BaseModel):
    """Частичное обновление профиля (PATCH /api/auth/me).

    avatar_url: отсутствие поля = не менять; явный null или пустая строка = очистить.
    """

    display_name: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=500)

    @field_validator('display_name')
    @classmethod
    def _check_display_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        name = v.strip()
        if not 1 <= len(name) <= 100:
            raise ValueError('Отображаемое имя должно быть от 1 до 100 символов')
        return name

    @field_validator('avatar_url')
    @classmethod
    def _check_avatar_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        url = v.strip()
        if not url:
            return None
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise ValueError('Некорректный формат URL аватара')
        return url


class PasswordChangeRequest(BaseModel):
    """Смена пароля (POST /api/auth/password)."""

    current_password: str = Field(min_length=1)
    new_password: str

    @field_validator('new_password')
    @classmethod
    def _check_new_password(cls, v: str) -> str:
        return check_password_strength(v)
