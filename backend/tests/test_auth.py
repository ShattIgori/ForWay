"""Интеграционные тесты аутентификации на реальной дев-базе forway.

Пользователи создаются с уникальными email вида test-<uuid>@example.com.
Очистка за собой в порядке, учитывающем FK: user_sessions → user_2fa_settings
→ users. Таблицы users/user_sessions/user_2fa_settings RLS-политиками не
покрыты, поэтому удаление через обычную сессию проходит без app.user_id.

Запуск: cd backend && .venv/Scripts/python.exe -m pytest tests -q
"""

import re
import uuid

import pyotp
import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.db.models import User, User2FASettings, UserSession
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)

PASSWORD = 'Passw0rd123'
CREATED_USER_IDS: list[int] = []


def _unique_email() -> str:
    return f'test-{uuid.uuid4().hex}@example.com'


def _register(
    email: str | None = None,
    password: str = PASSWORD,
    display_name: str = 'Тестовый Пользователь',
) -> tuple[dict, dict]:
    """Регистрация тестового пользователя; возвращает (credentials, response data)."""
    payload = {
        'email': email or _unique_email(),
        'password': password,
        'display_name': display_name,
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


def _wrong_totp_code(secret: str) -> str:
    """Детерминированно неверный 6-значный код (отличный от текущего валидного)."""
    valid = pyotp.TOTP(secret).now()
    return '000000' if valid != '000000' else '111111'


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


def test_health():
    response = client.get('/api/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_register_success_and_duplicate_email_conflict():
    creds, data = _register(email='Test-Dup@Example.com')
    assert isinstance(data['user_id'], int)
    # EmailStr нормализует домен к нижнему регистру
    assert data['email'] == 'Test-Dup@example.com'
    assert data['display_name'] == creds['display_name']

    # Дубликат email в другом регистре → 409
    response = client.post(
        '/api/auth/register',
        json={'email': 'test-dup@example.COM', 'password': PASSWORD, 'display_name': 'Другой'},
    )
    assert response.status_code == 409
    assert 'уже зарегистрирован' in response.json()['error']


def test_register_validation_errors():
    base = {'email': _unique_email(), 'password': PASSWORD, 'display_name': 'Имя'}

    bad_email = dict(base, email='not-an-email')
    assert client.post('/api/auth/register', json=bad_email).status_code == 422

    short_password = dict(base, password='short')
    assert client.post('/api/auth/register', json=short_password).status_code == 422

    no_digit_password = dict(base, password='onlyletters')
    assert client.post('/api/auth/register', json=no_digit_password).status_code == 422

    empty_name = dict(base, display_name='   ')
    assert client.post('/api/auth/register', json=empty_name).status_code == 422


def test_login_me_refresh_rotation_logout():
    creds, user = _register()

    # Неверный пароль → 401
    response = _login(creds['email'], 'WrongPass123')
    assert response.status_code == 401
    assert 'Неверный email или пароль' in response.json()['error']

    # Успешный вход → пара токенов и профиль
    response = _login(creds['email'])
    assert response.status_code == 200
    tokens = response.json()
    assert tokens['token_type'] == 'bearer'
    assert tokens['access_token'] and tokens['refresh_token']
    assert tokens['user']['user_id'] == user['user_id']
    assert tokens['user']['email'] == creds['email']
    assert tokens['user']['two_factor_enabled'] is False

    headers = _auth_headers(tokens['access_token'])

    # Текущий пользователь
    response = client.get('/api/auth/me', headers=headers)
    assert response.status_code == 200
    me = response.json()
    assert me['user_id'] == user['user_id']
    assert me['email'] == creds['email']
    assert me['two_factor_enabled'] is False
    assert me['created_at']

    # Refresh: ротация — новая пара, старая сессия отозвана
    response = client.post('/api/auth/refresh', json={'refresh_token': tokens['refresh_token']})
    assert response.status_code == 200
    rotated = response.json()
    assert rotated['refresh_token'] != tokens['refresh_token']
    # access-токены детерминированы в пределах секунды — главное, что пара обновилась

    response = client.post('/api/auth/refresh', json={'refresh_token': tokens['refresh_token']})
    assert response.status_code == 401

    # Logout отзывает сессию; повторный вызов идемпотентен
    response = client.post('/api/auth/logout', json={'refresh_token': rotated['refresh_token']})
    assert response.status_code == 200
    assert response.json() == {'success': True}

    response = client.post('/api/auth/refresh', json={'refresh_token': rotated['refresh_token']})
    assert response.status_code == 401

    response = client.post('/api/auth/logout', json={'refresh_token': rotated['refresh_token']})
    assert response.status_code == 200

    # Мусорный access-токен → 401
    response = client.get('/api/auth/me', headers=_auth_headers('garbage'))
    assert response.status_code == 401

    # Мусорный refresh-токен → 401
    response = client.post('/api/auth/refresh', json={'refresh_token': 'garbage'})
    assert response.status_code == 401


def test_blocked_account_gets_403():
    creds, user = _register()
    db = SessionLocal()
    try:
        db.query(User).filter(User.user_id == user['user_id']).update({'is_active': False})
        db.commit()
    finally:
        db.close()

    response = _login(creds['email'])
    assert response.status_code == 403
    assert 'заблокирована' in response.json()['error']


def test_login_rate_limit_blocks_after_five_failures():
    creds, _ = _register()
    for _ in range(5):
        response = _login(creds['email'], 'WrongPass123')
        assert response.status_code == 401

    # Шестая попытка — превышен лимит (даже с верным паролем)
    response = _login(creds['email'], 'WrongPass123')
    assert response.status_code == 429

    response = _login(creds['email'])
    assert response.status_code == 429


def test_two_factor_full_cycle():
    creds, user = _register()

    response = _login(creds['email'])
    assert response.status_code == 200
    access = response.json()['access_token']
    headers = _auth_headers(access)

    # Настройка: секрет + URI, 2FA пока выключена
    response = client.post('/api/auth/2fa/setup', headers=headers)
    assert response.status_code == 200
    setup = response.json()
    secret = setup['secret']
    assert secret
    assert setup['otpauth_uri'].startswith('otpauth://totp/')
    assert 'ForWay' in setup['otpauth_uri']

    response = client.get('/api/auth/me', headers=headers)
    assert response.json()['two_factor_enabled'] is False

    # Невалидный код подтверждения отклонён
    response = client.post('/api/auth/2fa/enable', headers=headers, json={'code': _wrong_totp_code(secret)})
    assert response.status_code == 401

    # Валидный код → включена, выдаются резервные коды (один раз открытым текстом)
    code = pyotp.TOTP(secret).now()
    response = client.post('/api/auth/2fa/enable', headers=headers, json={'code': code})
    assert response.status_code == 200
    backup_codes = response.json()['backup_codes']
    assert len(backup_codes) == 8
    assert all(re.fullmatch(r'[A-Z2-9]{4}-[A-Z2-9]{4}', c) for c in backup_codes)

    response = client.get('/api/auth/me', headers=headers)
    assert response.json()['two_factor_enabled'] is True

    # Вход требует второго фактора → 202 + pending_token
    response = _login(creds['email'])
    assert response.status_code == 202
    pending = response.json()
    assert pending['two_factor_required'] is True
    assert pending['pending_token']

    # Неверный код → 401
    response = client.post(
        '/api/auth/login/2fa',
        json={'pending_token': pending['pending_token'], 'code': _wrong_totp_code(secret)},
    )
    assert response.status_code == 401

    # Верный TOTP → полная пара токенов
    code = pyotp.TOTP(secret).now()
    response = client.post('/api/auth/login/2fa', json={'pending_token': pending['pending_token'], 'code': code})
    assert response.status_code == 200
    tokens = response.json()
    assert tokens['token_type'] == 'bearer'
    assert tokens['user']['user_id'] == user['user_id']
    assert tokens['user']['two_factor_enabled'] is True

    # Вход через одноразовый резервный код
    response = _login(creds['email'])
    assert response.status_code == 202
    pending = response.json()
    backup_code = backup_codes[0]
    response = client.post(
        '/api/auth/login/2fa',
        json={'pending_token': pending['pending_token'], 'code': backup_code},
    )
    assert response.status_code == 200

    # Использованный резервный код не принимается повторно
    response = _login(creds['email'])
    assert response.status_code == 202
    pending = response.json()
    response = client.post(
        '/api/auth/login/2fa',
        json={'pending_token': pending['pending_token'], 'code': backup_code},
    )
    assert response.status_code == 401

    # Отключение 2FA по коду TOTP
    code = pyotp.TOTP(secret).now()
    response = client.post('/api/auth/2fa/disable', headers=headers, json={'code': code})
    assert response.status_code == 200
    assert response.json()['two_factor_enabled'] is False

    response = client.get('/api/auth/me', headers=headers)
    assert response.json()['two_factor_enabled'] is False

    # После отключения вход снова выдаёт токены сразу
    response = _login(creds['email'])
    assert response.status_code == 200
