"""Alembic окружение для схемы forway.

target_metadata = Base.metadata (все модели app.db.models).

ВАЖНО: существующая схема создаётся скриптами db/01..03 по ТЗ и НЕ должна
реконструироваться автогенерацией. Alembic здесь — инструмент для будущих
изменений; новые миграции пишутся вручную (ревизия 0001 — пустая заглушка).
Строка подключения берётся из единой точки конфигурации app.core.config.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.db import models  # noqa: F401 — регистрация всех моделей в metadata
from app.db.base import Base

config = context.config

# Единая точка конфигурации: URL приложения и миграций совпадают
config.set_main_option('sqlalchemy.url', settings.DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Режим 'offline': SQL-скрипты без подключения к БД."""
    url = config.get_main_option('sqlalchemy.url')
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={'paramstyle': 'named'},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Режим 'online': миграции выполняются через соединение."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix='sqlalchemy.',
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
