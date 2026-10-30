"""Общие проверки доступа для доменных эндпоинтов (ФТ-20 — понятные отказы).

Все функции работают внутри сессии ``get_db_rls``: функции БД
``fn_is_member`` / ``fn_has_permission`` читают ``app.user_id``, который
установлен первой командой транзакции (см. app/db/session.py).
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models import Community


def get_community_or_404(db: Session, community_id: int) -> Community:
    """Сообщество по id; отсутствует — 404 (таблица communities не под RLS,
    поэтому проверка выполняется явно)."""
    community = db.get(Community, community_id)
    if community is None:
        raise NotFoundError('Сообщество не найдено')
    return community


def require_member(db: Session, community_id: int) -> None:
    """Требует активное членство в сообществе, иначе 403.

    Политики RLS дополнительно скрывают строки чужих сообществ на уровне
    таблиц, но для пользователя нужен понятный отказ до 404 «не найдено».
    """
    is_member = db.execute(
        text('SELECT forway.fn_is_member(:cid)'), {'cid': community_id}
    ).scalar()
    if not is_member:
        raise ForbiddenError('Вы не участник этого сообщества')


def require_permission(db: Session, user_id: int, community_id: int, permission_code: str) -> None:
    """Требует право доступа в сообществе, иначе 403 с указанием кода права."""
    has_permission = db.execute(
        text('SELECT forway.fn_has_permission(:uid, :cid, :code)'),
        {'uid': user_id, 'cid': community_id, 'code': permission_code},
    ).scalar()
    if not has_permission:
        raise ForbiddenError(f'Недостаточно прав (нужно: {permission_code})')
