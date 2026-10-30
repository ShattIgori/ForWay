"""Криптопримитивы аутентификации: Argon2id, JWT, TOTP, резервные коды, rate limit.

Соответствует ТЗ §1.4.2: пароли — Argon2id (64 МиБ, 3 итерации, 4 потока);
доступ — JWT HS256 (15 мин) + refresh-токен (30 дней, в БД только SHA-256);
2FA — TOTP RFC 6238 (30 с, 6 цифр), секрет зашифрован (Fernet), резервные
коды хранятся в виде SHA-256 хешей; защита от подбора — 5 попыток за 15 минут.
"""

import hashlib
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.exceptions import TooManyRequestsError, UnauthorizedError

# ---------------------------------------------------------------------------
# Пароли: Argon2id
# ---------------------------------------------------------------------------

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)


def hash_password(password: str) -> str:
    """Хеш пароля в формате Argon2id."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Проверка пароля против хеша Argon2id (без исключений наружу)."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, ValueError):
        return False


# ---------------------------------------------------------------------------
# JWT (HS256): access-токен и короткоживущий pending-токен для 2FA
# ---------------------------------------------------------------------------

ALGORITHM = 'HS256'
TOKEN_TYPE_ACCESS = 'access'
TOKEN_TYPE_PENDING_2FA = 'pending_2fa'
PENDING_TOKEN_TTL = 300  # 5 минут на ввод кода 2FA


def _create_token(user_id: int, token_type: str, ttl_seconds: int) -> str:
    now = datetime.now(UTC)
    payload = {
        'sub': str(user_id),
        'type': token_type,
        'iat': now,
        'exp': now + timedelta(seconds=ttl_seconds),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)


def _decode_token(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError('Срок действия токена истёк') from None
    except jwt.InvalidTokenError:
        raise UnauthorizedError('Недействительный токен') from None
    if payload.get('type') != expected_type:
        raise UnauthorizedError('Недействительный тип токена')
    return payload


def create_access_token(user_id: int) -> str:
    """Access-токен: claims {sub, type='access'}, TTL — из настроек."""
    return _create_token(user_id, TOKEN_TYPE_ACCESS, settings.ACCESS_TOKEN_TTL)


def decode_access_token(token: str) -> dict:
    """Декодирует access-токен, проверяя подпись, срок и тип."""
    return _decode_token(token, TOKEN_TYPE_ACCESS)


def create_pending_token(user_id: int) -> str:
    """Короткоживущий токен для второго шага входа с 2FA (5 минут)."""
    return _create_token(user_id, TOKEN_TYPE_PENDING_2FA, PENDING_TOKEN_TTL)


def decode_pending_token(token: str) -> dict:
    """Декодирует pending-токен 2FA, проверяя подпись, срок и тип."""
    return _decode_token(token, TOKEN_TYPE_PENDING_2FA)


# ---------------------------------------------------------------------------
# TOTP (RFC 6238) и шифрование секрета
# ---------------------------------------------------------------------------


def _fernet() -> Fernet:
    return Fernet(settings.TOTP_ENC_KEY.encode())


def generate_totp_secret() -> str:
    """Случайный base32-секрет для генерации TOTP-кодов."""
    return pyotp.random_base32()


def totp_provisioning_uri(secret: str, email: str) -> str:
    """URI для добавления аккаунта в приложение-аутентификатор."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name='ForWay')


def verify_totp(secret: str, code: str) -> bool:
    """Проверка шестизначного TOTP-кода с допуском в одно окно (±30 с)."""
    normalized = code.replace(' ', '').strip()
    if not normalized.isdigit():
        return False
    try:
        return bool(pyotp.TOTP(secret).verify(normalized, valid_window=1))
    except Exception:
        return False


def encrypt_totp_secret(secret: str) -> bytes:
    """Шифрование TOTP-секрета перед записью в user_2fa_settings."""
    return _fernet().encrypt(secret.encode())


def decrypt_totp_secret(encrypted: bytes) -> str:
    """Расшифровка TOTP-секрета из user_2fa_settings."""
    return _fernet().decrypt(encrypted).decode()


# ---------------------------------------------------------------------------
# Резервные коды: 8 штук формата XXXX-XXXX, в БД — только SHA-256 хеши
# ---------------------------------------------------------------------------

_BACKUP_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # без похожих 0/O, 1/I


def _new_backup_code() -> str:
    body = ''.join(secrets.choice(_BACKUP_ALPHABET) for _ in range(8))
    return f'{body[:4]}-{body[4:]}'


def generate_backup_codes(count: int = 8) -> list[str]:
    """Генерация списка одноразовых резервных кодов."""
    return [_new_backup_code() for _ in range(count)]


def hash_backup_code(code: str) -> str:
    """SHA-256 хеш резервного кода для хранения."""
    normalized = code.replace(' ', '').strip().upper()
    return hashlib.sha256(normalized.encode()).hexdigest()


def consume_backup_code(code: str, hashes: list[str] | None) -> list[str] | None:
    """Проверяет код и возвращает список хешей БЕЗ использованного.

    Возвращает None, если код не найден среди хешей.
    """
    if not hashes:
        return None
    digest = hash_backup_code(code)
    if digest not in hashes:
        return None
    remaining = [h for h in hashes if h != digest]
    return remaining


# ---------------------------------------------------------------------------
# Rate limiter входа: не более 5 неудачных попыток за 15 минут с одного IP
# ---------------------------------------------------------------------------

_LOGIN_WINDOW_SECONDS = 15 * 60
_LOGIN_MAX_ATTEMPTS = 5

_attempts: dict[str, list[float]] = {}
_attempts_lock = threading.Lock()


def _prune_old(timestamps: list[float], now: float) -> list[float]:
    return [t for t in timestamps if now - t < _LOGIN_WINDOW_SECONDS]


def record_failed_login(ip: str) -> None:
    """Фиксирует неудачную попытку входа с адреса."""
    now = time.monotonic()
    with _attempts_lock:
        _attempts[ip] = _prune_old(_attempts.get(ip, []), now) + [now]


def assert_login_allowed(ip: str) -> None:
    """Проверяет лимит попыток входа; при превышении бросает 429."""
    now = time.monotonic()
    with _attempts_lock:
        recent = _prune_old(_attempts.get(ip, []), now)
        _attempts[ip] = recent
    if len(recent) >= _LOGIN_MAX_ATTEMPTS:
        raise TooManyRequestsError(
            'Слишком много неудачных попыток входа. Попробуйте через 15 минут'
        )


def clear_failed_logins(ip: str) -> None:
    """Сбрасывает счётчик неудачных попыток (после успешного входа)."""
    with _attempts_lock:
        _attempts.pop(ip, None)


def reset_login_rate_limit() -> None:
    """Очищает rate limiter целиком (используется в тестах)."""
    with _attempts_lock:
        _attempts.clear()
