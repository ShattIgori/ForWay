"""Тесты ФАЗЫ 5: проекты, задачи, история статусов, комментарии."""

import pytest
from fastapi.testclient import TestClient

import helpers
from app.main import app

client = TestClient(app)


@pytest.fixture()
def ctx():
    """Сообщество с владельцем и проектом."""
    owner = helpers.make_user('Владелец Проектов')
    cid = helpers.make_community(owner)
    response = client.post(
        f'/api/communities/{cid}/projects',
        headers=helpers.auth_headers(owner),
        json={'name': 'Проект Альфа', 'start_date': '2026-01-01', 'due_date': '2026-12-31'},
    )
    assert response.status_code == 201, response.text
    return {'owner': owner, 'cid': cid, 'pid': response.json()['project_id']}


def test_project_crud_and_dates_check(ctx):
    owner = ctx['owner']

    # Список проектов с прогрессом
    response = client.get(f"/api/communities/{ctx['cid']}/projects", headers=helpers.auth_headers(owner))
    assert response.status_code == 200
    row = next(p for p in response.json() if p['project_id'] == ctx['pid'])
    assert row['tasks_total'] == 0 and row['tasks_done'] == 0
    assert row['status'] == 'active'

    # PATCH
    response = client.patch(
        f"/api/projects/{ctx['pid']}",
        headers=helpers.auth_headers(owner),
        json={'name': 'Проект Бета', 'status': 'on_hold'},
    )
    assert response.status_code == 200
    assert response.json()['name'] == 'Проект Бета'
    assert response.json()['community_id'] == ctx['cid']

    # Карточка
    response = client.get(f"/api/projects/{ctx['pid']}", headers=helpers.auth_headers(owner))
    assert response.status_code == 200
    assert response.json()['status'] == 'on_hold'

    # Нарушение CHECK дат (due < start) → 422
    response = client.post(
        f"/api/communities/{ctx['cid']}/projects",
        headers=helpers.auth_headers(owner),
        json={'name': 'Плохие даты', 'start_date': '2026-02-10', 'due_date': '2026-02-01'},
    )
    assert response.status_code == 422

    # Чужой проект → 404 (RLS)
    stranger = helpers.make_user('Незнакомец Проектов')
    response = client.get(f"/api/projects/{ctx['pid']}", headers=helpers.auth_headers(stranger))
    assert response.status_code == 404

    # Удаление пустого проекта → ок
    response = client.delete(f"/api/projects/{ctx['pid']}", headers=helpers.auth_headers(owner))
    assert response.status_code == 200


def test_project_delete_blocked_by_tasks(ctx):
    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(ctx['owner']),
        json={'title': 'Блокирующая задача'},
    )
    assert response.status_code == 201

    response = client.delete(f"/api/projects/{ctx['pid']}", headers=helpers.auth_headers(ctx['owner']))
    assert response.status_code == 409
    assert 'Нельзя удалить проект с задачами' in response.json()['error']


def test_task_create_history_and_done(ctx):
    owner = ctx['owner']

    # Создание задачи: reporter = текущий, position = 1
    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(owner),
        json={'title': 'Первая задача', 'priority': 'high'},
    )
    assert response.status_code == 201, response.text
    task = response.json()
    tid = task['task_id']
    assert task['position'] == 1
    assert task['reporter']['user_id'] == owner
    assert task['assignee'] is None
    assert task['status'] == 'todo'

    # История статусов содержит запись от триггера (old_status null)
    response = client.get(f'/api/tasks/{tid}/history', headers=helpers.auth_headers(owner))
    assert response.status_code == 200
    history = response.json()
    assert len(history) == 1
    assert history[0]['old_status'] is None
    assert history[0]['new_status'] == 'todo'
    assert history[0]['changed_by']['user_id'] == owner

    # Смена статуса на done → completed_at заполнен триггером, две записи истории
    response = client.patch(
        f'/api/tasks/{tid}',
        headers=helpers.auth_headers(owner),
        json={'status': 'done'},
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'done'
    assert response.json()['completed_at'] is not None

    response = client.get(f'/api/tasks/{tid}/history', headers=helpers.auth_headers(owner))
    history = response.json()
    assert len(history) == 2
    assert history[1]['old_status'] == 'todo'
    assert history[1]['new_status'] == 'done'

    # Вторая задача в todo получает position = 1 (первая уже в done)
    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(owner),
        json={'title': 'Вторая задача'},
    )
    assert response.json()['position'] == 1

    # Фильтр по статусу и сортировка
    response = client.get(
        f"/api/projects/{ctx['pid']}/tasks?status=todo", headers=helpers.auth_headers(owner)
    )
    titles = [t['title'] for t in response.json()]
    assert titles == ['Вторая задача']


def test_task_assignee_must_be_member(ctx):
    stranger = helpers.make_user('Не из сообщества')

    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(ctx['owner']),
        json={'title': 'Чужой исполнитель', 'assignee_id': stranger},
    )
    # Триггер trg_tasks_check_assignee → 409/422 с его русским сообщением
    assert response.status_code in (409, 422), response.text
    assert 'не является участником сообщества проекта' in response.json()['error']

    # Участник сообщества — исполнитель допустим
    member = helpers.make_user('Исполнитель')
    helpers.add_member(ctx['cid'], member, 'member')
    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(ctx['owner']),
        json={'title': 'Свой исполнитель', 'assignee_id': member},
    )
    assert response.status_code == 201, response.text
    assert response.json()['assignee']['user_id'] == member

    # Снятие исполнителя явным null
    tid = response.json()['task_id']
    response = client.patch(
        f'/api/tasks/{tid}',
        headers=helpers.auth_headers(ctx['owner']),
        json={'assignee_id': None},
    )
    assert response.status_code == 200
    assert response.json()['assignee'] is None


def test_task_update_permissions(ctx):
    owner = ctx['owner']
    assignee = helpers.make_user('Исполнитель-участник')
    other_member = helpers.make_user('Другой участник')
    moderator = helpers.make_user('Модератор задач')
    helpers.add_member(ctx['cid'], assignee, 'member')
    helpers.add_member(ctx['cid'], other_member, 'member')
    helpers.add_member(ctx['cid'], moderator, 'moderator')

    response = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(owner),
        json={'title': 'Задача прав', 'assignee_id': assignee},
    )
    tid = response.json()['task_id']
    tid2 = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(owner),
        json={'title': 'Чужая задача'},
    ).json()['task_id']

    # Исполнитель (task.update_own) меняет свою задачу
    response = client.patch(
        f'/api/tasks/{tid}',
        headers=helpers.auth_headers(assignee),
        json={'title': 'Переименована исполнителем'},
    )
    assert response.status_code == 200, response.text

    # Исполнитель не трогает чужую задачу (он не её assignee)
    response = client.patch(
        f'/api/tasks/{tid2}',
        headers=helpers.auth_headers(assignee),
        json={'title': 'Вторжение'},
    )
    assert response.status_code == 403

    # Участник без task.update_own на чужой задаче (не исполнитель) — 403
    response = client.patch(
        f'/api/tasks/{tid}',
        headers=helpers.auth_headers(other_member),
        json={'title': 'Вторжение 2'},
    )
    assert response.status_code == 403
    assert 'task.update' in response.json()['error']

    # Модератор (task.update_any) меняет любую задачу
    response = client.patch(
        f'/api/tasks/{tid2}',
        headers=helpers.auth_headers(moderator),
        json={'priority': 'critical'},
    )
    assert response.status_code == 200
    assert response.json()['priority'] == 'critical'

    # Удаление: модератору нельзя, владельцу можно
    response = client.delete(f'/api/tasks/{tid2}', headers=helpers.auth_headers(moderator))
    assert response.status_code == 403
    response = client.delete(f'/api/tasks/{tid2}', headers=helpers.auth_headers(owner))
    assert response.status_code == 200


def test_task_comments(ctx):
    owner = ctx['owner']
    member = helpers.make_user('Комментатор')
    analyst = helpers.make_user('Аналитик без слова')
    helpers.add_member(ctx['cid'], member, 'member')
    helpers.add_member(ctx['cid'], analyst, 'analyst')

    tid = client.post(
        f"/api/projects/{ctx['pid']}/tasks",
        headers=helpers.auth_headers(owner),
        json={'title': 'Задача с обсуждением'},
    ).json()['task_id']

    # Участник с comment.create пишет комментарий
    response = client.post(
        f'/api/tasks/{tid}/comments',
        headers=helpers.auth_headers(member),
        json={'body': 'Первый комментарий'},
    )
    assert response.status_code == 201, response.text
    comment = response.json()
    assert comment['author']['user_id'] == member

    # Список комментариев
    response = client.get(f'/api/tasks/{tid}/comments', headers=helpers.auth_headers(owner))
    assert [c['body'] for c in response.json()] == ['Первый комментарий']

    # Аналитик не имеет comment.create
    response = client.post(
        f'/api/tasks/{tid}/comments',
        headers=helpers.auth_headers(analyst),
        json={'body': 'Молчу'},
    )
    assert response.status_code == 403

    # Пустое тело → 422
    response = client.post(
        f'/api/tasks/{tid}/comments',
        headers=helpers.auth_headers(member),
        json={'body': ''},
    )
    assert response.status_code == 422

    # Чужая задача → 404 (RLS)
    stranger = helpers.make_user('Незнакомец Комментов')
    response = client.get(f'/api/tasks/{tid}/comments', headers=helpers.auth_headers(stranger))
    assert response.status_code == 404
