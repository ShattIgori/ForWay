"""Эндпоинты аутентификации: регистрация, вход, 2FA, обновление и отзыв сессий.

Контракт (используется фронтендом):
- POST /api/auth/register              → 201 {user_id, email, display_name}
- POST /api/auth/login                 → 200 {access_token, refresh_token, token_type, user}
                                       | 202 {two_factor_required, pending_token}
- POST /api/auth/login/2fa             → 200 {access_token, refresh_token, token_type, user}
- POST /api/auth/refresh               → 200 {access_token, refresh_token, token_type, user}
- POST /api/auth/logout                → {success: true} (идемпотентно)
- GET  /api/auth/me                    → профиль текущего пользователя
- POST /api/auth/2fa/setup|enable|disable — управление TOTP 2FA
"""

import hashlib
import ipaddress
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    DomainError,
    ForbiddenError,
    UnauthorizedError,
)
from app.db.models import User, User2FASettings, UserSession
from app.db.session import get_current_user_id, get_db
from app.schemas.auth import (
    MeUpdateRequest,
    PasswordChangeRequest,
    check_password_strength,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Схемы запросов
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str

    @field_validator('email')
    @classmethod
    def _check_email_length(cls, v: str) -> str:
        if len(v) > 254:
            raise ValueError('Email не должен превышать 254 символа')
        return v

    @field_validator('password')
    @classmethod
    def _check_password_strength(cls, v: str) -> str:
        return check_password_strength(v)

    @field_validator('display_name')
    @classmethod
    def _check_display_name(cls, v: str) -> str:
        name = v.strip()
        if not 1 <= len(name) <= 100:
            raise ValueError('Отображаемое имя должно быть от 1 до 100 символов')
        return name


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TwoFactorLoginRequest(BaseModel):
    pending_token: str
    code: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class TwoFactorCodeRequest(BaseModel):
    code: str


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------


def _client_ip(request: Request) -> str | None:
    """IP клиента; None, если значение не является корректным IP (inet-поле)."""
    host = request.client.host if request.client else None
    if not host:
        return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None


def _rate_limit_key(request: Request) -> str:
    """Ключ rate limiter: реальный IP либо заглушка для некорректных значений."""
    return _client_ip(request) or (request.client.host if request.client else 'unknown')


def _find_user_by_email(db: Session, email: str) -> User | None:
    return db.execute(
        select(User).where(func.lower(User.email) == email.lower())
    ).scalar_one_or_none()


def _user_payload(user: User) -> dict:
    two_fa = user.two_fa_settings
    return {
        'user_id': user.user_id,
        'email': user.email,
        'display_name': user.display_name,
        'avatar_url': user.avatar_url,
        'two_factor_enabled': bool(two_fa and two_fa.is_enabled),
    }


def _issue_tokens(db: Session, user: User, request: Request) -> dict:
    """Создаёт сессию (хеш refresh-токена) и возвращает пару токенов + профиль."""
    refresh_token = secrets.token_hex(32)  # 64 hex-символа
    now = datetime.now(UTC)
    session = UserSession(
        user_id=user.user_id,
        refresh_token_hash=hashlib.sha256(refresh_token.encode()).hexdigest(),
        ip_address=_client_ip(request),
        user_agent=(request.headers.get('user-agent') or None),
        expires_at=now + timedelta(seconds=settings.REFRESH_TOKEN_TTL),
    )
    db.add(session)
    user.last_login_at = now
    db.flush()
    return {
        'access_token': security.create_access_token(user.user_id),
        'refresh_token': refresh_token,
        'token_type': 'bearer',
        'user': _user_payload(user),
    }


def get_current_user(
    user_id: Annotated[int, Depends(get_current_user_id)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Текущий авторизованный пользователь (по access-токену)."""
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError('Пользователь не найден или заблокирован')
    return user


# ---------------------------------------------------------------------------
# Регистрация и вход
# ---------------------------------------------------------------------------


@router.post('/register', status_code=201)
def register(
    body: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Регистрация нового пользователя. Дубликат email (любой регистр) → 409."""
    if _find_user_by_email(db, body.email) is not None:
        raise ConflictError('Пользователь с таким email уже зарегистрирован')
    user = User(
        email=body.email,
        password_hash=security.hash_password(body.password),
        display_name=body.display_name.strip(),
        is_active=True,
    )
    db.add(user)
    db.flush()  # дубликат по unique-индексу lower(email) отсекается глобальным 409-обработчиком
    return {'user_id': user.user_id, 'email': user.email, 'display_name': user.display_name}


@router.post('/login', response_model=None)
def login(
    body: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """Вход по email/паролю; при включённой 2FA — 202 с pending-токеном."""
    ip = _rate_limit_key(request)
    security.assert_login_allowed(ip)

    user = _find_user_by_email(db, body.email)
    if user is None or not security.verify_password(user.password_hash, body.password):
        security.record_failed_login(ip)
        raise UnauthorizedError('Неверный email или пароль')
    if not user.is_active:
        raise ForbiddenError('Учётная запись заблокирована')

    security.clear_failed_logins(ip)
    two_fa = user.two_fa_settings
    if two_fa is not None and two_fa.is_enabled:
        return JSONResponse(
            status_code=202,
            content={
                'two_factor_required': True,
                'pending_token': security.create_pending_token(user.user_id),
            },
        )
    return _issue_tokens(db, user, request)


@router.post('/login/2fa')
def login_2fa(
    body: TwoFactorLoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Второй шаг входа: код TOTP или одноразовый резервный код."""
    payload = security.decode_pending_token(body.pending_token)
    user = db.get(User, int(payload['sub']))
    if user is None or not user.is_active:
        raise UnauthorizedError('Сессия входа недействительна, повторите вход')
    two_fa = user.two_fa_settings
    if two_fa is None or not two_fa.is_enabled:
        raise UnauthorizedError('Двухфакторная аутентификация не включена')

    # Сначала проверяем резервный код (одноразовый, удаляем при совпадении)
    ok = False
    remaining = security.consume_backup_code(body.code, two_fa.backup_codes_hash)
    if remaining is not None:
        two_fa.backup_codes_hash = remaining
        ok = True
    else:
        secret = security.decrypt_totp_secret(two_fa.totp_secret_enc)
        ok = security.verify_totp(secret, body.code)
    if not ok:
        raise UnauthorizedError('Неверный код двухфакторной аутентификации')

    security.clear_failed_logins(_rate_limit_key(request))
    return _issue_tokens(db, user, request)


# ---------------------------------------------------------------------------
# Сессии: обновление и выход
# ---------------------------------------------------------------------------


def _find_session_by_refresh(db: Session, refresh_token: str) -> UserSession | None:
    digest = hashlib.sha256(refresh_token.encode()).hexdigest()
    return db.execute(
        select(UserSession).where(UserSession.refresh_token_hash == digest)
    ).scalar_one_or_none()


@router.post('/refresh')
def refresh(
    body: RefreshRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Ротация refresh-токена: старая сессия отзывается, выпускается новая пара."""
    session = _find_session_by_refresh(db, body.refresh_token)
    now = datetime.now(UTC)
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at <= now
    ):
        raise UnauthorizedError('Недействительный или истёкший токен обновления')
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError('Недействительный или истёкший токен обновления')
    session.revoked_at = now
    db.flush()
    return _issue_tokens(db, user, request)


@router.post('/logout')
def logout(
    body: LogoutRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Отзыв сессии по refresh-токену. Идемпотентен: повторный вызов — успех."""
    session = _find_session_by_refresh(db, body.refresh_token)
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        db.flush()
    return {'success': True}


# ---------------------------------------------------------------------------
# Текущий пользователь
# ---------------------------------------------------------------------------


@router.get('/me')
def me(user: Annotated[User, Depends(get_current_user)]) -> dict:
    """Профиль текущего авторизованного пользователя."""
    return _profile_payload(user)


@router.patch('/me')
def update_me(
    body: MeUpdateRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Частичное обновление профиля: display_name и/или avatar_url."""
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.flush()
    return _profile_payload(user)


def _profile_payload(user: User) -> dict:
    """Полный профиль пользователя (единый вид для GET и PATCH /me)."""
    two_fa = user.two_fa_settings
    return {
        'user_id': user.user_id,
        'email': user.email,
        'display_name': user.display_name,
        'avatar_url': user.avatar_url,
        'created_at': user.created_at,
        'two_factor_enabled': bool(two_fa and two_fa.is_enabled),
    }


@router.post('/password')
def change_password(
    body: PasswordChangeRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Смена пароля: проверка текущего, отзыв всех refresh-сессий.

    Access-токен не содержит идентификатора сессии, поэтому текущую сессию
    отличить невозможно — отзываются все активные сеансы пользователя.
    """
    if not security.verify_password(user.password_hash, body.current_password):
        raise UnauthorizedError('Неверный текущий пароль')
    if body.new_password == body.current_password:
        raise ConflictError('Новый пароль совпадает со старым')
    user.password_hash = security.hash_password(body.new_password)
    now = datetime.now(UTC)
    db.query(UserSession).filter(
        UserSession.user_id == user.user_id,
        UserSession.revoked_at.is_(None),
    ).update({'revoked_at': now}, synchronize_session=False)
    db.flush()
    return {'success': True, 'message': 'Пароль изменён, остальные сеансы завершены'}


# ---------------------------------------------------------------------------
# Управление двухфакторной аутентификацией (требуется авторизация)
# ---------------------------------------------------------------------------


@router.post('/2fa/setup')
def two_fa_setup(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Начало настройки 2FA: новый секрет; до подтверждения 2FA выключена."""
    secret = security.generate_totp_secret()
    record = user.two_fa_settings
    if record is None:
        record = User2FASettings(user_id=user.user_id)
        db.add(record)
    record.totp_secret_enc = security.encrypt_totp_secret(secret)
    record.is_enabled = False
    record.enabled_at = None
    db.flush()
    return {
        'secret': secret,
        'otpauth_uri': security.totp_provisioning_uri(secret, user.email),
    }


@router.post('/2fa/enable')
def two_fa_enable(
    body: TwoFactorCodeRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Подтверждение настройки 2FA кодом; возвращает резервные коды (один раз)."""
    record = user.two_fa_settings
    if record is None:
        raise DomainError('Сначала выполните настройку 2FA', status_code=400)
    secret = security.decrypt_totp_secret(record.totp_secret_enc)
    if not security.verify_totp(secret, body.code):
        raise UnauthorizedError('Неверный код подтверждения')
    codes = security.generate_backup_codes()
    record.is_enabled = True
    record.enabled_at = datetime.now(UTC)
    record.backup_codes_hash = [security.hash_backup_code(code) for code in codes]
    db.flush()
    return {'backup_codes': codes}


@router.post('/2fa/disable')
def two_fa_disable(
    body: TwoFactorCodeRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    """Отключение 2FA кодом; секрет очищается (колонка NOT NULL — пустое значение)."""
    record = user.two_fa_settings
    if record is None or not record.is_enabled:
        raise DomainError('Двухфакторная аутентификация не включена', status_code=400)
    secret = security.decrypt_totp_secret(record.totp_secret_enc)
    if not security.verify_totp(secret, body.code):
        raise UnauthorizedError('Неверный код подтверждения')
    record.is_enabled = False
    record.enabled_at = None
    record.backup_codes_hash = None
    record.totp_secret_enc = security.encrypt_totp_secret('')  # очистка секрета
    db.flush()
    return {'success': True, 'two_factor_enabled': False}
