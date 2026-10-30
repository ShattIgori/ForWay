"""Эндпоинты активности и аналитики сообщества (ФАЗА 7).

- GET  /api/communities/{cid}/activity        → журнал активности (триггеры)
- POST /api/communities/{cid}/health/recalc   → пересчёт fn_calc_health (analytics.view)
- GET  /api/communities/{cid}/health          → {latest, history} (analytics.view)
- GET  /api/communities/{cid}/segments        → forway.v_member_segments (analytics.view)
- GET  /api/communities/{cid}/progress        → forway.v_project_progress (analytics.view)

Представления v_member_segments и v_project_progress живут в схеме БД —
обращаемся через text(), ORM-моделей для них нет.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.db.session import get_current_user_id, get_db_rls

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


@router.get('/communities/{cid}/activity')
def list_activity(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict]:
    """Последние записи журнала активности сообщества (сначала новые)."""
    require_member(db, cid)
    rows = db.execute(
        text(
            'SELECT a.activity_id, a.user_id, u.display_name AS user_name, '
            '       a.action_type, a.entity_type, a.entity_id, a.details, a.created_at '
            'FROM forway.activity_log a '
            'LEFT JOIN forway.users u ON u.user_id = a.user_id '
            'WHERE a.community_id = :cid '
            'ORDER BY a.activity_id DESC LIMIT :limit'
        ),
        {'cid': cid, 'limit': limit},
    ).mappings().all()
    return [
        {
            'activity_id': row['activity_id'],
            'user': (
                {'user_id': row['user_id'], 'display_name': row['user_name']}
                if row['user_id'] is not None
                else None
            ),
            'action_type': row['action_type'],
            'entity_type': row['entity_type'],
            'entity_id': row['entity_id'],
            'details': row['details'],
            'created_at': row['created_at'],
        }
        for row in rows
    ]


def _serialize_metric(row: dict) -> dict:
    return {
        'metric_id': row['metric_id'],
        'community_id': row['community_id'],
        'period_start': row['period_start'],
        'period_end': row['period_end'],
        'members_total': row['members_total'],
        'active_share': row['active_share'],
        'ontime_share': row['ontime_share'],
        'engagement_share': row['engagement_share'],
        'retention_share': row['retention_share'],
        'health_index': row['health_index'],
        'calculated_at': row['calculated_at'],
    }


_METRIC_SQL = (
    'SELECT metric_id, community_id, period_start, period_end, members_total, '
    '       active_share, ontime_share, engagement_share, retention_share, '
    '       health_index, calculated_at '
    'FROM forway.health_metrics '
    'WHERE community_id = :cid '
    'ORDER BY period_end DESC, metric_id DESC '
)


@router.post('/communities/{cid}/health/recalc')
def recalc_health(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Пересчёт индекса здоровья за последние 30 дней (fn_calc_health, upsert по периоду)."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'analytics.view')
    db.execute(text('SELECT forway.fn_calc_health(:cid)'), {'cid': cid})
    row = db.execute(text(_METRIC_SQL + 'LIMIT 1'), {'cid': cid}).mappings().one()
    return {'latest': _serialize_metric(dict(row))}


@router.get('/communities/{cid}/health')
def get_health(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Актуальная строка health_metrics и история пересчётов (последние 12)."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'analytics.view')
    rows = db.execute(text(_METRIC_SQL + 'LIMIT 12'), {'cid': cid}).mappings().all()
    history = [_serialize_metric(dict(row)) for row in rows]
    return {'latest': history[0] if history else None, 'history': history}


@router.get('/communities/{cid}/segments')
def get_segments(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Сегментация участников и риск оттока (представление v_member_segments)."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'analytics.view')
    rows = db.execute(
        text(
            'SELECT user_id, display_name, days_cur, days_prev, last_activity, segment, churn_risk '
            'FROM forway.v_member_segments '
            'WHERE community_id = :cid '
            'ORDER BY days_cur DESC, user_id'
        ),
        {'cid': cid},
    ).mappings().all()
    return [dict(row) for row in rows]


@router.get('/communities/{cid}/progress')
def get_progress(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Прогресс проектов сообщества (представление v_project_progress)."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'analytics.view')
    rows = db.execute(
        text(
            'SELECT project_id, project, tasks_total, tasks_done, tasks_overdue, done_percent '
            'FROM forway.v_project_progress '
            'WHERE community_id = :cid '
            'ORDER BY project_id'
        ),
        {'cid': cid},
    ).mappings().all()
    return [dict(row) for row in rows]
