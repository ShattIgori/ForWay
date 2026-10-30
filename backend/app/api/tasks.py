"""Эндпоинты задач: канбан, история статусов, комментарии (ФАЗА 5).

- GET    /api/projects/{pid}/tasks?status= → список (status, position)
- POST   /api/projects/{pid}/tasks         → создание (task.create)
- GET    /api/tasks/{tid}                  → карточка задачи
- PATCH  /api/tasks/{tid}                  → право task.update_any либо task.update_own у исполнителя
- DELETE /api/tasks/{tid}                  → task.delete
- GET    /api/tasks/{tid}/history          → история статусов (триггер)
- GET    /api/tasks/{tid}/comments         → без удалённых
- POST   /api/tasks/{tid}/comments         → comment.create

История статусов, completed_at и запись в activity_log пишутся триггерами
схемы (db/02_logic.sql) — сервер их только читает. Исполнитель проверяется
триггером trg_tasks_check_assignee → 422 с его русским сообщением.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.api.projects import get_project_or_404
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models import Comment, Task, TaskStatus
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.tasks import CommentCreate, TaskCreate, TaskUpdate

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


def get_task_or_404(db: Session, task_id: int) -> Task:
    """Задача по id; с учётом RLS чужая задача выглядит как отсутствующая."""
    task = db.get(Task, task_id)
    if task is None:
        raise NotFoundError('Задача не найдена')
    return task


def _task_community_id(db: Session, task: Task) -> int:
    return db.execute(
        text('SELECT community_id FROM forway.projects WHERE project_id = :pid'),
        {'pid': task.project_id},
    ).scalar_one()


def _serialize_task_row(row: dict) -> dict:
    return {
        'task_id': row['task_id'],
        'project_id': row['project_id'],
        'title': row['title'],
        'description': row['description'],
        'status': row['status'],
        'priority': row['priority'],
        'due_date': row['due_date'],
        'position': row['position'],
        'completed_at': row['completed_at'],
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
        'assignee': (
            {'user_id': row['assignee_id'], 'display_name': row['assignee_name']}
            if row['assignee_id'] is not None
            else None
        ),
        'reporter': {'user_id': row['reporter_id'], 'display_name': row['reporter_name']},
    }


_TASK_ROW_SQL = (
    'SELECT t.task_id, t.project_id, t.title, t.description, t.status::text AS status, '
    '       t.priority::text AS priority, t.due_date, t.position, '
    '       t.completed_at, t.created_at, t.updated_at, '
    '       t.assignee_id, au.display_name AS assignee_name, '
    '       t.reporter_id, ru.display_name AS reporter_name '
    'FROM forway.tasks t '
    'JOIN forway.users ru ON ru.user_id = t.reporter_id '
    'LEFT JOIN forway.users au ON au.user_id = t.assignee_id '
)


def _fetch_task_row(db: Session, task_id: int) -> dict:
    row = db.execute(
        text(_TASK_ROW_SQL + 'WHERE t.task_id = :tid'),
        {'tid': task_id},
    ).mappings().one()
    return dict(row)


@router.get('/projects/{pid}/tasks')
def list_tasks(
    pid: int,
    user_id: CurrentUser,
    db: DbRls,
    status: Annotated[TaskStatus | None, Query()] = None,
) -> list[dict]:
    """Задачи проекта, отсортированные по статусу и позиции (канбан).

    Фильтр status опционален; некорректное значение → 422 валидацией.
    """
    project = get_project_or_404(db, pid)
    require_member(db, project.community_id)
    if status is None:
        rows = db.execute(
            text(_TASK_ROW_SQL + 'WHERE t.project_id = :pid ORDER BY t.status, t.position, t.task_id'),
            {'pid': pid},
        ).mappings().all()
    else:
        # отдельный вариант запроса, чтобы не смешивать NULL-фильтр и сравнение
        rows = db.execute(
            text(
                _TASK_ROW_SQL
                + 'WHERE t.project_id = :pid AND t.status::text = :st '
                'ORDER BY t.position, t.task_id'
            ),
            {'pid': pid, 'st': status.value},
        ).mappings().all()
    return [_serialize_task_row(dict(row)) for row in rows]


@router.post('/projects/{pid}/tasks', status_code=201)
def create_task(
    pid: int,
    body: TaskCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Создание задачи (task.create); reporter — текущий пользователь.

    Позиция в рамках проекта для выбранного статуса: max(position) + 1.
    Исполнитель-чужак отсекается триггером → 422 с текстом триггера.
    """
    project = get_project_or_404(db, pid)
    require_member(db, project.community_id)
    require_permission(db, user_id, project.community_id, 'task.create')
    position = db.execute(
        text(
            'SELECT coalesce(max(position), 0) + 1 FROM forway.tasks '
            'WHERE project_id = :pid AND status = :st'
        ),
        {'pid': pid, 'st': body.status.value},
    ).scalar_one()
    task = Task(
        project_id=pid,
        title=body.title,
        description=body.description,
        status=body.status,
        priority=body.priority,
        assignee_id=body.assignee_id,
        reporter_id=user_id,
        due_date=body.due_date,
        position=position,
    )
    db.add(task)
    db.flush()
    db.refresh(task)
    return _serialize_task_row(_fetch_task_row(db, task.task_id))


@router.get('/tasks/{tid}')
def get_task(
    tid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Карточка задачи."""
    task = get_task_or_404(db, tid)
    require_member(db, _task_community_id(db, task))
    return _serialize_task_row(_fetch_task_row(db, tid))


def _assert_task_update_allowed(db: Session, user_id: int, community_id: int, task: Task) -> None:
    """Право на изменение задачи: task.update_any любому, либо task.update_own исполнителю."""
    if db.execute(
        text('SELECT forway.fn_has_permission(:uid, :cid, :code)'),
        {'uid': user_id, 'cid': community_id, 'code': 'task.update_any'},
    ).scalar():
        return
    is_own_assignee = task.assignee_id == user_id
    has_own = db.execute(
        text('SELECT forway.fn_has_permission(:uid, :cid, :code)'),
        {'uid': user_id, 'cid': community_id, 'code': 'task.update_own'},
    ).scalar()
    if not (has_own and is_own_assignee):
        raise ForbiddenError('Недостаточно прав (нужно: task.update_any или task.update_own)')


@router.patch('/tasks/{tid}')
def update_task(
    tid: int,
    body: TaskUpdate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Частичное обновление задачи.

    Явный null в assignee_id снимает исполнителя (поле вне exclude_unset —
    не трогается). completed_at и история статусов обновляются триггерами.
    """
    task = get_task_or_404(db, tid)
    community_id = _task_community_id(db, task)
    require_member(db, community_id)
    _assert_task_update_allowed(db, user_id, community_id, task)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    db.flush()
    db.refresh(task)  # подтянуть completed_at/updated_at, выставленные триггерами
    return _serialize_task_row(_fetch_task_row(db, tid))


@router.delete('/tasks/{tid}')
def delete_task(
    tid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Удаление задачи (task.delete).

    Удаляем raw-SQL: у роли forway_app отозван DELETE на task_status_history
    (append-only), поэтому каскад через ORM невозможен — дочерние строки
    (история статусов, комментарии) снимает ON DELETE CASCADE на стороне БД.
    """
    task = get_task_or_404(db, tid)
    community_id = _task_community_id(db, task)
    require_member(db, community_id)
    require_permission(db, user_id, community_id, 'task.delete')
    db.execute(text('DELETE FROM forway.tasks WHERE task_id = :tid'), {'tid': tid})
    db.flush()
    return {'success': True}


@router.get('/tasks/{tid}/history')
def get_task_history(
    tid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """История смен статусов задачи (пишется триггером trg_tasks_status_history)."""
    task = get_task_or_404(db, tid)
    require_member(db, _task_community_id(db, task))
    rows = db.execute(
        text(
            'SELECT h.history_id, h.old_status::text AS old_status, h.new_status::text AS new_status, '
            '       h.changed_by, u.display_name AS changed_by_name, h.changed_at '
            'FROM forway.task_status_history h '
            'LEFT JOIN forway.users u ON u.user_id = h.changed_by '
            'WHERE h.task_id = :tid '
            'ORDER BY h.history_id'
        ),
        {'tid': tid},
    ).mappings().all()
    return [
        {
            'history_id': row['history_id'],
            'old_status': row['old_status'],
            'new_status': row['new_status'],
            'changed_by': (
                {'user_id': row['changed_by'], 'display_name': row['changed_by_name']}
                if row['changed_by'] is not None
                else None
            ),
            'changed_at': row['changed_at'],
        }
        for row in rows
    ]


@router.get('/tasks/{tid}/comments')
def list_comments(
    tid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Комментарии задачи; удалённые (is_deleted) не возвращаются."""
    task = get_task_or_404(db, tid)
    require_member(db, _task_community_id(db, task))
    rows = db.execute(
        text(
            'SELECT c.comment_id, c.author_id, u.display_name AS author_name, '
            '       c.body, c.created_at, c.edited_at '
            'FROM forway.comments c '
            'JOIN forway.users u ON u.user_id = c.author_id '
            'WHERE c.task_id = :tid AND NOT c.is_deleted '
            'ORDER BY c.comment_id'
        ),
        {'tid': tid},
    ).mappings().all()
    return [
        {
            'comment_id': row['comment_id'],
            'author': {'user_id': row['author_id'], 'display_name': row['author_name']},
            'body': row['body'],
            'created_at': row['created_at'],
            'edited_at': row['edited_at'],
        }
        for row in rows
    ]


@router.post('/tasks/{tid}/comments', status_code=201)
def create_comment(
    tid: int,
    body: CommentCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Комментарий к задаче (comment.create); активность пишет триггер."""
    task = get_task_or_404(db, tid)
    community_id = _task_community_id(db, task)
    require_member(db, community_id)
    require_permission(db, user_id, community_id, 'comment.create')
    comment = Comment(task_id=tid, author_id=user_id, body=body.body)
    db.add(comment)
    db.flush()
    db.refresh(comment)
    return {
        'comment_id': comment.comment_id,
        'author': {'user_id': user_id, 'display_name': _display_name(db, user_id)},
        'body': comment.body,
        'created_at': comment.created_at,
        'edited_at': comment.edited_at,
    }


def _display_name(db: Session, user_id: int) -> str:
    return db.execute(
        text('SELECT display_name FROM forway.users WHERE user_id = :uid'),
        {'uid': user_id},
    ).scalar_one()
