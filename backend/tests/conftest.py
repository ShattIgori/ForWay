import sys
from pathlib import Path

# Гарантируем импортируемость app.* и helpers независимо от каталога запуска pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest  # noqa: E402

import helpers  # noqa: E402,F401  (после настройки sys.path)


@pytest.fixture(autouse=True)
def _cleanup_domain():
    """После каждого теста чистим созданные доменные данные (сообщества, пользователей)."""
    yield
    helpers.cleanup()
