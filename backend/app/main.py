"""Точка входа FastAPI-приложения ForWay.

Обработка ошибок (ФТ-20 — понятные сообщения об ошибках ввода и отказах доступа):
- RequestValidationError → 422 с русским сообщением и списком полей;
- доменные DomainError (401/403/404/409/429) → JSON {error: сообщение};
- IntegrityError → 409/422 с маппингом sqlstate на русские сообщения
  (23505 → 409 дубликат, 23503 → 409 ссылочная целостность, 23514 → 422,
  текст триггера проверки исполнителя задачи передаётся как есть);
- прочие ошибки SQLAlchemy → 500 «Внутренняя ошибка сервера».
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api import analytics, chat, communities, events, export, ideas, projects, tasks
from app.api.auth import router as auth_router
from app.core.config import settings
from app.core.exceptions import DomainError

logger = logging.getLogger(__name__)

app = FastAPI(title='ForWay API')

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)

app.include_router(auth_router, prefix='/api/auth', tags=['auth'])
app.include_router(communities.router, prefix='/api', tags=['communities'])
app.include_router(projects.router, prefix='/api', tags=['projects'])
app.include_router(tasks.router, prefix='/api', tags=['tasks'])
app.include_router(chat.router, prefix='/api', tags=['chat'])
app.include_router(events.router, prefix='/api', tags=['events'])
app.include_router(ideas.router, prefix='/api', tags=['ideas'])
app.include_router(analytics.router, prefix='/api', tags=['analytics'])
app.include_router(export.router, prefix='/api', tags=['export'])


@app.get('/api/health')
def health() -> dict:
    """Проверка живости сервиса."""
    return {'status': 'ok'}


# --- Отдача собранного фронтенда (frontend/dist) одним сервером с API ---
# Позволяет запускать платформу одной командой без nginx для dev/демо
# и публиковать на домене через обратный прокси (см. ops/nginx.conf.sample).
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

FRONTEND_DIST = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'

if FRONTEND_DIST.is_dir():
    app.mount('/assets', StaticFiles(directory=FRONTEND_DIST / 'assets'), name='assets')

    @app.get('/{full_path:path}', include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        """SPA-fallback: статика из dist, всё остальное — index.html."""
        if full_path:
            candidate = (FRONTEND_DIST / full_path).resolve()
            if candidate.is_file() and FRONTEND_DIST in candidate.parents:
                return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / 'index.html')


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 с понятным русским описанием ошибок валидации (ФТ-20)."""
    details: list[dict] = []
    for err in exc.errors():
        loc = ' → '.join(str(part) for part in err.get('loc', []) if part not in ('body',))
        message = err.get('msg', 'некорректное значение')
        if message.startswith('Value error, '):
            message = message[len('Value error, '):]
        details.append({'field': loc or '—', 'message': message})
    first = details[0]['message'] if details else 'некорректные данные запроса'
    return JSONResponse(
        status_code=422,
        content={'error': f'Ошибка валидации: {first}', 'details': details},
    )


# Маппинг sqlstate PostgreSQL на русские сообщения об ошибках целостности
_INTEGRITY_MESSAGES = {
    '23505': 'Запись с такими данными уже существует',
    '23503': 'Нарушение ссылочной целостности данных',
    '23514': 'Нарушение ограничений целостности данных',
    '23502': 'Отсутствует обязательное поле',
}
# sqlstate → HTTP-статус: нарушения CHECK (23514) — 422, остальные конфликты — 409
_INTEGRITY_STATUS = {'23505': 409, '23503': 409, '23514': 422, '23502': 409}


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """Нарушения целостности БД → 409/422 с русским сообщением.

    Исключение триггера trg_tasks_check_assignee приходит с sqlstate 23514
    (check_violation) и его русским текстом — отдаём его как есть, остальные
    нарушения CHECK (например, даты проекта) заменяем общим сообщением.
    """
    sqlstate = getattr(getattr(exc, 'orig', None), 'sqlstate', None)
    logger.warning('IntegrityError (sqlstate=%s) на %s: %s', sqlstate, request.url.path, exc)
    message = _INTEGRITY_MESSAGES.get(sqlstate, 'Конфликт данных при сохранении')
    if sqlstate == '23514':
        diag = getattr(getattr(exc, 'orig', None), 'diag', None)
        primary = (getattr(diag, 'message_primary', None) or '') if diag is not None else ''
        if 'не является участником сообщества проекта' in primary:
            message = primary  # текст RAISE EXCEPTION триггера — уже на русском
    return JSONResponse(status_code=_INTEGRITY_STATUS.get(sqlstate, 409), content={'error': message})


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Прочие ошибки БД → 500 без раскрытия деталей."""
    logger.exception('Ошибка базы данных на %s', request.url.path)
    return JSONResponse(status_code=500, content={'error': 'Внутренняя ошибка сервера'})


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    """Доменные ошибки: 401/403/404/409/429 с готовым русским сообщением."""
    return JSONResponse(status_code=exc.status_code, content={'error': exc.detail})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Необработанные исключения → 500."""
    logger.exception('Необработанная ошибка на %s', request.url.path)
    return JSONResponse(status_code=500, content={'error': 'Внутренняя ошибка сервера'})
