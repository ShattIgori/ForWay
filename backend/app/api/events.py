"""Эндпоинты событий сообщества (ФАЗА 6).

- GET    /api/communities/{cid}/events → лента событий (нужно членство)
- POST   /api/communities/{cid}/events → создание (event.manage)
- GET    /api/events/{eid}             → карточка (event.manage)
- PATCH  /api/events/{eid}             → изменение (event.manage)
- DELETE /api/events/{eid}             → удаление (event.manage)

Нарушение CHECK «ends_at >= starts_at» отсекается базой → 422.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.core.exceptions import NotFoundError
from app.db.models import Event
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.events import EventCreate, EventUpdate

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]

_EVENT_ROW_SQL = (
    'SELECT e.event_id, e.community_id, e.title, e.description, e.location, '
    '       e.starts_at, e.ends_at, e.created_at, '
    '       e.creator_id, u.display_name AS creator_name '
    'FROM forway.events e '
    'JOIN forway.users u ON u.user_id = e.creator_id '
)


def get_event_or_404(db: Session, event_id: int) -> Event:
    """Событие по id; с учётом RLS чужое событие выглядит как отсутствующее."""
    event = db.get(Event, event_id)
    if event is None:
        raise NotFoundError('Событие не найдено')
    return event


def _serialize(row: dict) -> dict:
    return {
        'event_id': row['event_id'],
        'community_id': row['community_id'],
        'title': row['title'],
        'description': row['description'],
        'location': row['location'],
        'starts_at': row['starts_at'],
        'ends_at': row['ends_at'],
        'created_at': row['created_at'],
        'creator': {'user_id': row['creator_id'], 'display_name': row['creator_name']},
    }


def _fetch_event_row(db: Session, event_id: int) -> dict:
    row = db.execute(
        text(_EVENT_ROW_SQL + 'WHERE e.event_id = :eid'),
        {'eid': event_id},
    ).mappings().one()
    return dict(row)


@router.get('/communities/{cid}/events')
def list_events(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """События сообщества, от ближайших к дальним."""
    require_member(db, cid)
    rows = db.execute(
        text(_EVENT_ROW_SQL + 'WHERE e.community_id = :cid ORDER BY e.starts_at, e.event_id'),
        {'cid': cid},
    ).mappings().all()
    return [_serialize(dict(row)) for row in rows]


@router.post('/communities/{cid}/events', status_code=201)
def create_event(
    cid: int,
    body: EventCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Создание события (event.manage); creator — текущий пользователь."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'event.manage')
    event = Event(
        community_id=cid,
        creator_id=user_id,
        title=body.title,
        description=body.description,
        location=body.location,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
    )
    db.add(event)
    db.flush()  # CHECK «ends_at >= starts_at» → 422
    db.refresh(event)
    return _serialize(_fetch_event_row(db, event.event_id))


@router.get('/events/{eid}')
def get_event(
    eid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Карточка события (event.manage — по матрице прав ТЗ)."""
    event = get_event_or_404(db, eid)
    require_member(db, event.community_id)
    require_permission(db, user_id, event.community_id, 'event.manage')
    return _serialize(_fetch_event_row(db, eid))


@router.patch('/events/{eid}')
def update_event(
    eid: int,
    body: EventUpdate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Частичное обновление события (event.manage)."""
    event = get_event_or_404(db, eid)
    require_member(db, event.community_id)
    require_permission(db, user_id, event.community_id, 'event.manage')
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(event, field, value)
    db.flush()  # CHECK «ends_at >= starts_at» → 422
    db.refresh(event)
    return _serialize(_fetch_event_row(db, eid))


@router.delete('/events/{eid}')
def delete_event(
    eid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Удаление события (event.manage)."""
    event = get_event_or_404(db, eid)
    require_member(db, event.community_id)
    require_permission(db, user_id, event.community_id, 'event.manage')
    db.delete(event)
    db.flush()
    return {'success': True}
