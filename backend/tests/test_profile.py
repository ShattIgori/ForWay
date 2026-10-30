"""Интеграционные тесты личного профиля: PATCH /api/auth/me и POST /api/auth/password.

Пользователи создаются через API с уникальными email, очистка за собой
в порядке FK: user_sessions → user_2fa_settings → users (как в test_auth).
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.db.models import User, User2FASettings, UserSession
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)

PASSWORD = 'Passw0rd123'
NEW_PASSWORD = 'N3wPassword'
CREATED_USER_IDS: list[int] = []


def _unique_email() -> str:
    return f'test-{uuid.uuid4().hex}@example.com'


def _register(password: str = PASSWORD) -> tuple[dict, dict]:
    payload = {
        'email': _unique_email(),
        'password': password,
        'display_name': 'Профиль Тестовый',
    }
    response = client.post('/api/auth/register', json=payload)
    assert response.status_code == 201, response.text
    data = response.json()
    CREATED_USER_IDS.append(data['user_id'])
    return payload, data


def _login(email: str, password: str = PASSWORD):
    return client.post('/api/auth/login', json={'email': email, 'password': password})


def _auth_headers(access_token: str) -> dict:
    return {'Authorization': f'Bearer {access_token}'}


@pytest.fixture(autouse=True)
def _isolate_rate_limiter():
    """Rate limiter общий на процесс — сбрасываем до и после каждого теста."""
    security.reset_login_rate_limit()
    yield
    security.reset_login_rate_limit()


@pytest.fixture(autouse=True)
def _cleanup_users():
    """Удаляем созданных тестовых пользователей с учётом порядка FK."""
    yield
    if not CREATED_USER_IDS:
        return
    db = SessionLocal()
    try:
        for user_id in CREATED_USER_IDS:
            db.query(UserSession).filter(UserSession.user_id == user_id).delete()
            db.query(User2FASettings).filter(User2FASettings.user_id == user_id).delete()
            db.query(User).filter(User.user_id == user_id).delete()
        db.commit()
    finally:
        CREATED_USER_IDS.clear()
        db.close()


def test_patch_me_display_name_and_avatar_url():
    creds, _ = _register()
    tokens = _login(creds['email']).json()
    headers = _auth_headers(tokens['access_token'])

    # Обновляем оба поля → профиль в том же виде, что у GET /me
    response = client.patch(
        '/api/auth/me',
        headers=headers,
        json={'display_name': '  Новое Имя  ', 'avatar_url': 'https://example.com/avatar.png'},
    )
    assert response.status_code == 200, response.text
    profile = response.json()
    assert profile['display_name'] == 'Новое Имя'  # пробелы обрезаны
    assert profile['avatar_url'] == 'https://example.com/avatar.png'
    assert profile['email'] == creds['email']
    assert profile['two_factor_enabled'] is False

    # GET /me подтверждает сохранение
    response = client.get('/api/auth/me', headers=headers)
    assert response.status_code == 200
    assert response.json()['display_name'] == 'Новое Имя'
    assert response.json()['avatar_url'] == 'https://example.com/avatar.png'

    # Частичное обновление: только avatar_url; затем очистка явным null
    response = client.patch(
        '/api/auth/me', headers=headers, json={'avatar_url': 'https://cdn.example.org/a.jpg'}
    )
    assert response.json()['avatar_url'] == 'https://cdn.example.org/a.jpg'
    response = client.patch('/api/auth/me', headers=headers, json={'avatar_url': None})
    assert response.json()['avatar_url'] is None
    assert response.json()['display_name'] == 'Новое Имя'  # display_name не тронут


def test_patch_me_validation_errors():
    creds, _ = _register()
    headers = _auth_headers(_login(creds['email']).json()['access_token'])

    # Пустое/пробельное имя → 422
    response = client.patch('/api/auth/me', headers=headers, json={'display_name': '   '})
    assert response.status_code == 422
    response = client.patch('/api/auth/me', headers=headers, json={'display_name': ''})
    assert response.status_code == 422

    # Некорректный URL → 422
    response = client.patch('/api/auth/me', headers=headers, json={'avatar_url': 'not-a-url'})
    assert response.status_code == 422
    response = client.patch('/api/auth/me', headers=headers, json={'avatar_url': 'ftp://example.com'})
    assert response.status_code == 422

    # Слишком длинные значения → 422
    response = client.patch('/api/auth/me', headers=headers, json={'display_name': 'а' * 101})
    assert response.status_code == 422
    response = client.patch(
        '/api/auth/me', headers=headers, json={'avatar_url': f'https://example.com/{"a" * 490}'}
    )
    assert response.status_code == 422

    # Без авторизации → 401
    response = client.patch('/api/auth/me', json={'display_name': 'Имя'})
    assert response.status_code == 401


def test_change_password_full_cycle():
    creds, _ = _register()
    tokens = _login(creds['email']).json()
    headers = _auth_headers(tokens['access_token'])

    # Неверный текущий пароль → 401
    response = client.post(
        '/api/auth/password',
        headers=headers,
        json={'current_password': 'WrongPass1', 'new_password': NEW_PASSWORD},
    )
    assert response.status_code == 401
    assert 'Неверный текущий пароль' in response.json()['error']

    # Новый пароль совпадает со старым → 409
    response = client.post(
        '/api/auth/password',
        headers=headers,
        json={'current_password': PASSWORD, 'new_password': PASSWORD},
    )
    assert response.status_code == 409
    assert 'совпадает со старым' in response.json()['error']

    # Слабый новый пароль → 422 (проверка pydantic до вызова эндпоинта)
    response = client.post(
        '/api/auth/password',
        headers=headers,
        json={'current_password': PASSWORD, 'new_password': 'short'},
    )
    assert response.status_code == 422

    # Успешная смена → старые сеансы отозваны
    response = client.post(
        '/api/auth/password',
        headers=headers,
        json={'current_password': PASSWORD, 'new_password': NEW_PASSWORD},
    )
    assert response.status_code == 200, response.text
    assert response.json()['success'] is True
    assert 'Пароль изменён' in response.json()['message']

    # Старая refresh-сессия отозвана
    response = client.post('/api/auth/refresh', json={'refresh_token': tokens['refresh_token']})
    assert response.status_code == 401

    # Старый пароль не подходит, новый — подходит
    assert _login(creds['email'], PASSWORD).status_code == 401
    fresh = _login(creds['email'], NEW_PASSWORD)
    assert fresh.status_code == 200
    fresh_tokens = fresh.json()

    # Новая сессия работает; access-токен старой сессии всё ещё валиден (не отзывается)
    response = client.get('/api/auth/me', headers=_auth_headers(fresh_tokens['access_token']))
    assert response.status_code == 200
    response = client.get('/api/auth/me', headers=headers)
    assert response.status_code == 200


def test_change_password_requires_auth():
    response = client.post(
        '/api/auth/password',
        json={'current_password': PASSWORD, 'new_password': NEW_PASSWORD},
    )
    assert response.status_code == 401
