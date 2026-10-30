"""Доменные исключения API: несут HTTP-статус и русское сообщение об ошибке."""

from fastapi import HTTPException


class DomainError(HTTPException):
    """Базовое исключение предметной области."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(status_code=status_code, detail=detail)


class UnauthorizedError(DomainError):
    """Ошибка аутентификации (401)."""

    def __init__(self, detail: str = 'Требуется авторизация'):
        super().__init__(detail=detail, status_code=401)


class ForbiddenError(DomainError):
    """Отказ в доступе (403)."""

    def __init__(self, detail: str = 'Доступ запрещён'):
        super().__init__(detail=detail, status_code=403)


class NotFoundError(DomainError):
    """Ресурс не найден (404)."""

    def __init__(self, detail: str = 'Не найдено'):
        super().__init__(detail=detail, status_code=404)


class ConflictError(DomainError):
    """Конфликт данных, например дубликат уникального поля (409)."""

    def __init__(self, detail: str = 'Конфликт данных'):
        super().__init__(detail=detail, status_code=409)


class TooManyRequestsError(DomainError):
    """Превышен лимит попыток (429)."""

    def __init__(self, detail: str = 'Слишком много попыток, повторите позже'):
        super().__init__(detail=detail, status_code=429)
