# AGENTS.md — ForWay

Файл для ИИ-агентов, работающих с этим репозиторием. Отражает текущее состояние: проект переписан по ТЗ (`kimi_context.txt`) на стек **PostgreSQL + FastAPI + React/TypeScript**. Старая Django-реализация — в `legacy/`, не используется и не поддерживается.

## Обзор

ForWay — веб-платформа управления сообществами, проектами и задачами с аналитикой активности и «индексом здоровья» сообщества (курсовой проект). Язык интерфейса, комментариев, docstrings и документации — **русский**.

## Технологический стек

- PostgreSQL 18 (ТЗ допускает 16+): схема `forway`, 21 таблица, ENUM-типы `task_status`/`task_priority`, триггеры PL/pgSQL, представления `v_project_progress`/`v_member_segments`, функция `fn_calc_health`, RLS-политики, роли СУБД `forway_app` (приложение), `forway_analyst`, `forway_backup`
- Backend: Python 3.13, FastAPI, SQLAlchemy 2.0 (typed mapped), Alembic (пустая стартовая миграция — схема создаётся скриптами `db/`), Pydantic
- Frontend: React 18 + TypeScript + Vite, react-router-dom 7, Chart.js; без CSS-фреймворков (нео-брутализм, CSS в :root-переменных)
- Auth: Argon2id (argon2-cffi, t=3, m=64 МиБ, p=4), JWT access 15 мин + refresh 30 дней (в БД SHA-256 хеш), 2FA TOTP (секрет шифруется Fernet, 8 резервных кодов по SHA-256), rate limit входа 5/15 мин на IP

## Структура

```
backend/app/
  main.py          # FastAPI, CORS, обработчики ошибок (ФТ-20), отдача frontend/dist (SPA-fallback)
  core/            # config.py (pydantic-settings, env), security.py (Argon2id/JWT/TOTP/backup-коды),
                   # exceptions.py (DomainError 401/403/404/409/429 на русском)
  db/              # base.py (Base, schema='forway'), session.py (engine, get_db, get_db_rls), models.py
  api/             # auth, communities, projects, tasks, chat, events, ideas, analytics, export, deps
  schemas/         # Pydantic-схемы по доменам
frontend/src/      # api/ (client, types, index), context/AuthContext, components/, pages/ (+pages/community/)
db/                # 01_schema.sql, 02_logic.sql, 03_security.sql (дословно из ТЗ) + 04_reference.sql
                   # ИСТОЧНИК ИСТИНЫ СХЕМЫ. Модели/миграции НЕ должны пересоздавать таблицы (create_type=False).
ops/               # backup.sh/.bat (ТЗ §4.1.5), nginx.conf.sample (плейсхолдер __DOMAIN__)
scripts/           # deploy_db.sh (идемпотентно), seed_control_example.py, verify_control_example.py
legacy/            # старая Django-реализация (архив)
run.sh / run.bat   # единый запуск: PostgreSQL -> БД -> сид -> сборка фронта -> uvicorn :8000
```

## Ключевые механизмы (менять с осторожностью)

- **RLS**: каждый запрос к RLS-таблицам (projects, tasks, chat_messages, events, ideas, activity_log) идёт через `get_db_rls`, которая ПЕРВОЙ командой транзакции выполняет `SET LOCAL app.user_id = '<id>'` (int-каст, литерал — PostgreSQL не принимает параметры в SET). Триггеры и `fn_is_member` читают эту настройку. `get_db()` — без настройки, для публичных эндпоинтов (users/user_sessions RLS не покрыты).
- **search_path**: сессия устанавливает `SET LOCAL search_path = forway, public` (триггеры `tf_tasks_check_assignee`/`tf_tasks_status_history` созданы без `SET search_path`, а search_path роли `forway_app` — `"$user", public`).
- **Триггеры вместо кода**: activity_log, task_status_history, completed_at, проверка исполнителя — в БД. Прямые INSERT в эти таблицы в сидах — только под `SET session_replication_role = 'replica'`.
- **Иммутабельность журнала**: у `forway_app` отозваны UPDATE/DELETE на `activity_log` и `task_status_history`; DELETE задач идёт через raw SQL (ORM-cascade упрётся в права).
- **Маппинг ошибок** (main.py): IntegrityError по sqlstate — 23505→409, 23503→409, 23514→422 (текст EXCEPTION триггера исполнителя пробрасывается как есть), 23502→409; RequestValidationError→422 с полями.

## Команды

```bash
bash run.sh                  # запуск платформы (prod: :8000; --dev / --build / --port N / --no-seed)
bash scripts/deploy_db.sh    # развёртывание БД (пропускает, если схема есть)
bash ops/backup.sh           # дамп в ./backups (14 дневных + 8 недельных)
cd backend && .venv/Scripts/python.exe -m pytest tests -q     # все тесты (реальная БД, уникальные данные, чистят за собой)
backend/.venv/Scripts/python.exe scripts/seed_control_example.py    # контрольный набор ТЗ §4.2
backend/.venv/Scripts/python.exe scripts/verify_control_example.py  # §4.2.1–4.2.7, exit 0 = всё OK
```

## Соглашения

- Новые эндпоинты: router в `app/api/`, prefix `/api`, проверки «существование → fn_is_member → fn_has_permission» с русскими DomainError; Pydantic-схемы в `app/schemas/`.
- Изменения схемы БД: ТОЛЬКО через новые SQL-скрипты/миграции, синхронно с `backend/app/db/models.py`; `db/01–03` — дословно из ТЗ, не редактировать (04_reference — справочники, можно расширять новыми правами).
- Тесты: pytest + TestClient на реальной БД; уникальные email `test-<uuid>@example.com`; очистка за собой в порядке FK. Не ломать сид-данные контрольного примера (тесты не должны полагаться на пустую БД).
- Сид/верификация должны оставаться детерминированными: ИЗ = 76.59 (IT-клуб) и 75.00 (волонтёрский центр), 436 записей активности, 26 задач, 12 пользователей.

## Безопасность (осознанные допущения учебного проекта)

- Локально настроен trust-аутентификация PostgreSQL для 127.0.0.1 (pg_hba.conf) — убрать при публикации наружу.
- Пароли ролей СУБД из `db/03_security.sql` — демонстрационные (`*_Pa55-change-me`); в проде сменить (ALTER ROLE) и обновить `DATABASE_URL` в `backend/.env`.
- CORS берётся из `CORS_ORIGINS` + `DOMAIN` (backend/.env); `.env` в git не коммитится (см. `.env.example`).
- Заблокированный пользователь (users.is_active=false) не может войти (403), сессии при этом не отзываются автоматически.
