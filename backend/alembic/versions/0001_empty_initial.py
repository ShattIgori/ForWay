"""Пустая начальная миграция.

Схема создаётся скриптами db/01..03 по ТЗ; Alembic — для будущих изменений.
Эта ревизия фиксирует точку отсчёта: база уже развёрнута, изменений нет.

Revision ID: 0001
Revises: -
Create Date: 2026-01-01 00:00:00.000000

"""
from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
