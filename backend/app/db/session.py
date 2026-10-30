"""Сессии SQLAlchemy и зависимости FastAPI, включая поддержку Row-Level Security.

Ключевой момент: RLS-политики схемы forway опираются на настройку
``app.user_id``, которую сервер обязан установить ПЕРВОЙ командой в транзакции.
Без неё политики скроют все строки, а триггеры не увидят текущего пользователя.
Поэтому для авторизованных операций используется ``get_db_rls`` — зависимость,
которая открывает сессию и выполняет ``SET LOCAL app.user_id = '<id>'``.
SET LOCAL действует до commit/rollback транзакции (SQLAlchemy 2.0 начинает
транзакцию неявно — autobegin — при первом execute).
"""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

# Единый движок на приложение; pre_ping отсекает мёртвые соединения из пула
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Сессия БЕЗ установки app.user_id — для публичных эндпоинтов.

    Таблицы users/user_sessions/user_2fa_settings RLS-политиками не покрыты,
    поэтому register/login/refresh могут работать через обычную сессию.
    search_path устанавливается для единообразия: ORM и raw-SQL квалифицируют
    схему forway явно, поэтому значение ни на что не влияет.
    """
    db = SessionLocal()
    try:
        db.execute(text('SET LOCAL search_path = forway, public'))
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_current_user_id(
    authorization: Annotated[str | None, Header()] = None,
) -> int:
    """Извлекает идентификатор пользователя из заголовка Authorization: Bearer.

    Отдельной зависимостью, чтобы ``get_db_rls`` получала уже готовый user_id.
    """
    from app.core.security import decode_access_token  # локальный импорт против циклов

    if not authorization:
        raise UnauthorizedError('Отсутствует заголовок Authorization')
    scheme, _, token = authorization.partition(' ')
    if scheme.lower() != 'bearer' or not token.strip():
        raise UnauthorizedError('Некорректный заголовок Authorization')
    payload = decode_access_token(token.strip())
    return int(payload['sub'])


def get_db_rls(
    user_id: Annotated[int, Depends(get_current_user_id)],
) -> Generator[Session, None, None]:
    """Сессия с установленным ``app.user_id`` — для эндпоинтов под RLS.

    Первая команда транзакции — SET LOCAL app.user_id, далее все запросы
    видят строки согласно политикам RLS, а триггеры — текущего пользователя.
    SET LOCAL search_path = forway нужен триггерам без собственного
    SET search_path (tf_tasks_check_assignee, tf_tasks_status_history):
    роль forway_app по умолчанию имеет search_path "$user", public.
    """
    uid = int(user_id)  # строгая типизация: безопасно подставить в SQL-строку
    db = SessionLocal()
    try:
        db.execute(text('SET LOCAL search_path = forway, public'))
        db.execute(text(f"SET LOCAL app.user_id = '{uid}'"))
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
