# ForWay

Информационная веб-платформа управления сообществами, проектами и задачами с аналитикой активности и «индексом здоровья» сообщества. Курсовой проект по ТЗ (`kimi_context.txt`).

## Стек

- **PostgreSQL 18** (совместимо с ТЗ 16): схема `forway`, 21 таблица, ENUM-типы, триггеры PL/pgSQL, представления, **RLS-политики**, роли СУБД `forway_app` / `forway_analyst` / `forway_backup`
- **Backend**: Python 3.13 + FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic
- **Frontend**: React 18 + TypeScript + Vite + Chart.js (свой CSS, стиль «нео-брутализм», русский интерфейс)
- **Аутентификация**: Argon2id, JWT (access 15 мин + refresh 30 дней, в БД — SHA-256 хеш), 2FA по TOTP с резервными кодами, анти-брутфорс (5 попыток / 15 мин)

## Быстрый старт (Windows)

```bat
run.bat
```

Единый сценарий: проверяет PostgreSQL и при необходимости развёртывает БД (`db/01–04`), загружает контрольный пример в пустую базу, собирает фронтенд и запускает **один сервер** на `http://localhost:8000` (API + SPA, документация API — `/docs`).

Демо-данные (создаёт `scripts/seed_control_example.py` при первом запуске): 12 пользователей, 2 сообщества («IT-клуб «Байт»», «Волонтёрский центр «Шаг навстречу»»), 4 проекта, 26 задач, 436 записей активности. Пароль всех демо-пользователей: `pass1234` (email'ы — в начале скрипта сида).

Режимы: `run.bat --dev` (фронт с hot-reload на :5173), `run.bat --build` (пересборка), `run.bat --port 9000`, `run.bat --no-seed`.

### Ручной запуск

```bash
bash scripts/deploy_db.sh                                   # БД (идемпотентно)
backend/.venv/Scripts/python.exe scripts/seed_control_example.py  # демо-данные
cd frontend && npm install && npm run build                 # фронт
cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Разработка

```bash
cd backend && .venv/Scripts/python.exe -m pytest tests -q   # тесты (реальная БД, чистят за собой)
bash scripts/seed_control_example.py                        # сброс и загрузка контрольного примера
bash scripts/verify_control_example.py                      # проверки ТЗ §4.2 (индекс здоровья 76.59 / 75.00)
```

Структура: `backend/app` (api / core / db / services / schemas), `frontend/src` (pages / components / api), `db/` (SQL-скрипты ТЗ — источник истины схемы), `ops/` (backup, nginx), `scripts/` (развёртывание, сид, верификация), `legacy/` — старая Django-реализация (архив, не используется).

## Эксплуатация

- Резервные копии: `ops/backup.sh` / `ops/backup.bat` (ежедневно 02:00, ротация 14 дневных + 8 недельных, роль `forway_backup` — только чтение). Восстановление — в конце `backup.sh`.
- Переменные окружения: см. `.env.example` (секреты, TTL токенов, `DOMAIN`, `HEALTH_CRON` — расписание пересчёта индекса здоровья, см. endpoint `/api/communities/{id}/health/recalc`).
- Безопасность: пароли — Argon2id (OWASP), сессии отзываемы, журнал активности и история статусов иммутабельны на уровне прав БД, RLS изолирует данные сообществ (проверка `fn_is_member`).

## Соответствие ТЗ

Функциональные требования ФТ-01…ФТ-20 — реализованы; контрольный пример §4.2 воспроизводится скриптами `scripts/`: регистрация и ограничения целостности, матрица прав RBAC, триггеры истории/журнала, однократность голосования, RLS и иммутабельность журнала, индекс здоровья (IT-клуб 76.59, волонтёрский центр 75.00), экспорт задач в CSV (18 строк) с записью в журнал экспорта.
