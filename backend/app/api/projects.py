"""Эндпоинты проектов сообщества (ФАЗА 5).

- GET    /api/communities/{cid}/projects → список с прогрессом по задачам
- POST   /api/communities/{cid}/projects → создание (project.create)
- GET    /api/projects/{pid}             → карточка проекта
- PATCH  /api/projects/{pid}             → изменение (project.create)
- DELETE /api/projects/{pid}             → удаление (project.create), нельзя при живых задачах

Таблица projects покрыта RLS: чужие проекты невидимы, поэтому отсутствие
строки трактуем как 404 «Проект не найден».
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import Project
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.projects import ProjectCreate, ProjectUpdate

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


def get_project_or_404(db: Session, project_id: int) -> Project:
    """Проект по id; с учётом RLS чужой проект выглядит как отсутствующий."""
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError('Проект не найден')
    return project


def _serialize(project: Project) -> dict:
    return {
        'project_id': project.project_id,
        'community_id': project.community_id,
        'name': project.name,
        'description': project.description,
        'status': project.status,
        'start_date': project.start_date,
        'due_date': project.due_date,
        'created_by': project.created_by,
        'created_at': project.created_at,
    }


@router.get('/communities/{cid}/projects')
def list_projects(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Проекты сообщества с количеством задач и числом выполненных."""
    require_member(db, cid)
    rows = db.execute(
        text(
            'SELECT p.project_id, p.name, p.description, p.status, '
            '       p.start_date, p.due_date, p.created_at, '
            '       count(t.task_id) AS tasks_total, '
            "       count(t.task_id) FILTER (WHERE t.status = 'done') AS tasks_done "
            'FROM forway.projects p '
            'LEFT JOIN forway.tasks t ON t.project_id = p.project_id '
            'WHERE p.community_id = :cid '
            'GROUP BY p.project_id '
            'ORDER BY p.project_id'
        ),
        {'cid': cid},
    ).mappings().all()
    return [dict(row) for row in rows]


@router.post('/communities/{cid}/projects', status_code=201)
def create_project(
    cid: int,
    body: ProjectCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Создание проекта (project.create); created_by — текущий пользователь."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'project.create')
    project = Project(
        community_id=cid,
        name=body.name,
        description=body.description,
        status=body.status,
        start_date=body.start_date,
        due_date=body.due_date,
        created_by=user_id,
    )
    db.add(project)
    db.flush()  # нарушение CHECK дат (23514) → 422 через глобальный обработчик
    db.refresh(project)
    return _serialize(project)


@router.get('/projects/{pid}')
def get_project(
    pid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Карточка проекта (включая community_id)."""
    project = get_project_or_404(db, pid)
    require_member(db, project.community_id)
    return _serialize(project)


@router.patch('/projects/{pid}')
def update_project(
    pid: int,
    body: ProjectUpdate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Частичное обновление проекта (project.create)."""
    project = get_project_or_404(db, pid)
    require_member(db, project.community_id)
    require_permission(db, user_id, project.community_id, 'project.create')
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    db.flush()  # CHECK дат → 422
    return _serialize(project)


@router.delete('/projects/{pid}')
def delete_project(
    pid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Удаление проекта (project.create).

    FK задач каскадный, поэтому блокируем удаление вручную: проект с задачами
    удалить нельзя (409), чтобы не потерять историю статусов и активность.
    """
    project = get_project_or_404(db, pid)
    require_member(db, project.community_id)
    require_permission(db, user_id, project.community_id, 'project.create')
    tasks_count = db.execute(
        text('SELECT count(*) FROM forway.tasks WHERE project_id = :pid'),
        {'pid': pid},
    ).scalar_one()
    if tasks_count > 0:
        raise ConflictError('Нельзя удалить проект с задачами')
    db.delete(project)
    db.flush()
    return {'success': True}
