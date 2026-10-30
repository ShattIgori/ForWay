"""Эндпоинт экспорта данных сообщества (ФАЗА 7).

GET /api/communities/{cid}/export/{export_type}?format=csv|xlsx

- export_type: tasks | activity | members | health
- format: csv (text/csv, UTF-8 с BOM, разделитель «,», русские заголовки)
        | xlsx (openpyxl в BytesIO)

Каждый вызов фиксируется в таблице exports (user_id, export_type,
file_format, rows_count) ДО отдачи файла. Имя файла: forway-<type>-<YYYYMMDD>.<fmt>.
"""

import csv
import io
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.db.models import Export
from app.db.session import get_current_user_id, get_db_rls

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]

ExportType = Literal['tasks', 'activity', 'members', 'health']
ExportFormat = Literal['csv', 'xlsx']

# Русские заголовки колонок и SQL-выборки данных (без ограничения по числу строк)
_QUERIES: dict[str, tuple[list[str], str]] = {
    'tasks': (
        ['id', 'проект', 'название', 'статус', 'приоритет', 'исполнитель', 'срок', 'создана', 'выполнена'],
        'SELECT t.task_id, p.name, t.title, t.status::text, t.priority::text, '
        '       coalesce(au.display_name, \'\'), t.due_date, t.created_at::date, t.completed_at::date '
        'FROM forway.tasks t '
        'JOIN forway.projects p ON p.project_id = t.project_id '
        'LEFT JOIN forway.users au ON au.user_id = t.assignee_id '
        'WHERE p.community_id = :cid '
        'ORDER BY t.task_id',
    ),
    'activity': (
        ['id', 'пользователь', 'действие', 'тип объекта', 'объект', 'детали', 'время'],
        'SELECT a.activity_id, coalesce(u.display_name, \'\'), a.action_type, a.entity_type, '
        '       coalesce(a.entity_id::text, \'\'), coalesce(a.details::text, \'\'), a.created_at '
        'FROM forway.activity_log a '
        'LEFT JOIN forway.users u ON u.user_id = a.user_id '
        'WHERE a.community_id = :cid '
        'ORDER BY a.activity_id',
    ),
    'members': (
        ['id', 'имя', 'статус', 'дата вступления', 'роли'],
        'SELECT cm.user_id, u.display_name, cm.status, cm.joined_at::date, '
        '       coalesce((SELECT string_agg(r.role_code, \', \' ORDER BY r.rank DESC) '
        '                 FROM forway.member_roles mr '
        '                 JOIN forway.roles r ON r.role_id = mr.role_id '
        '                 WHERE mr.community_id = cm.community_id AND mr.user_id = cm.user_id), \'\') '
        'FROM forway.community_members cm '
        'JOIN forway.users u ON u.user_id = cm.user_id '
        'WHERE cm.community_id = :cid '
        'ORDER BY cm.joined_at, cm.user_id',
    ),
    'health': (
        ['id', 'период с', 'период по', 'участников', 'активность', 'в срок', 'вовлечённость', 'удержание', 'индекс', 'рассчитан'],
        'SELECT metric_id, period_start, period_end, members_total, active_share, '
        '       ontime_share, engagement_share, retention_share, health_index, calculated_at '
        'FROM forway.health_metrics '
        'WHERE community_id = :cid '
        'ORDER BY period_end, metric_id',
    ),
}

_XLSX_MEDIA = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _to_csv(headers: list[str], rows: list[tuple]) -> bytes:
    """CSV: UTF-8 с BOM (для Excel), разделитель «,», первая строка — заголовки."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=',')
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue().encode('utf-8-sig')


def _to_xlsx(sheet_title: str, headers: list[str], rows: list[tuple]) -> bytes:
    """XLSX через openpyxl в памяти (BytesIO)."""
    from openpyxl import Workbook  # локальный импорт: тяжёлая библиотека

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title[:31]
    sheet.append(headers)
    for row in rows:
        sheet.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


@router.get('/communities/{cid}/export/{export_type}')
def export_data(
    cid: int,
    export_type: ExportType,
    user_id: CurrentUser,
    db: DbRls,
    format: Annotated[ExportFormat, Query()] = 'csv',
) -> Response:
    """Экспорт данных сообщества (data.export) в CSV или XLSX."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'data.export')

    headers, query = _QUERIES[export_type]
    rows = [tuple(row) for row in db.execute(text(query), {'cid': cid}).all()]

    # Фиксируем факт экспорта ДО отдачи файла
    record = Export(
        community_id=cid,
        user_id=user_id,
        export_type=export_type,
        file_format=format,
        rows_count=len(rows),
    )
    db.add(record)
    db.flush()

    if format == 'csv':
        content: bytes = _to_csv(headers, rows)
        media_type = 'text/csv; charset=utf-8'
    else:
        content = _to_xlsx(export_type, headers, rows)
        media_type = _XLSX_MEDIA

    stamp = datetime.now().strftime('%Y%m%d')
    filename = f'forway-{export_type}-{stamp}.{format}'
    return Response(
        content=content,
        media_type=media_type,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
