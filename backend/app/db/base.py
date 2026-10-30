"""Базовый класс моделей SQLAlchemy.

Все таблицы проекта живут в схеме ``forway`` (создаётся скриптами db/*.sql,
НЕ средствами SQLAlchemy/Alembic).
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Декларативный базовый класс с метаданными схемы forway."""

    metadata = MetaData(schema='forway')
