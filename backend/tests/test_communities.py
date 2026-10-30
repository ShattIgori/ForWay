"""Тесты ФАЗЫ 4: сообщества, участники, заявки, роли и матрица прав (ТЗ §4.2.2)."""

import pytest
from fastapi.testclient import TestClient

import helpers
from app.main import app

client = TestClient(app)

ALL_PERMISSIONS = {
    'community.manage', 'members.manage', 'roles.assign', 'project.create',
    'task.create', 'task.update_any', 'task.update_own', 'task.delete',
    'comment.create', 'chat.write', 'chat.moderate', 'event.manage',
    'idea.create', 'vote.cast', 'analytics.view', 'data.export',
}


@pytest.fixture()
def ctx():
    """Сообщество (join_policy=request) со владельцем."""
    owner = helpers.make_user('Владелец Тестовый')
    cid = helpers.make_community(owner, join_policy='request')
    return {'owner': owner, 'cid': cid}


def test_create_and_list_communities():
    owner = helpers.make_user('Создатель')
    stranger = helpers.make_user('Незнакомец')

    # Создание через API → создатель owner, сообщество сразу в «моих»
    response = client.post(
        '/api/communities',
        headers=helpers.auth_headers(owner),
        json={'name': 'Тестовое Сообщество', 'slug': helpers.unique('club'), 'visibility': 'public'},
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created['my_roles'] == ['owner', 'member']
    assert created['visibility'] == 'public'
    assert created['join_policy'] == 'request'

    # Невалидный slug → 422
    response = client.post(
        '/api/communities',
        headers=helpers.auth_headers(owner),
        json={'name': 'X', 'slug': 'Bad Slug!'},
    )
    assert response.status_code == 422

    # Дубликат slug → 409
    response = client.post(
        '/api/communities',
        headers=helpers.auth_headers(stranger),
        json={'name': 'Другой', 'slug': created['slug']},
    )
    assert response.status_code == 409

    # Каталог: у владельца — в mine, у чужака — в discover
    response = client.get('/api/communities', headers=helpers.auth_headers(owner))
    assert response.status_code == 200
    mine = response.json()['mine']
    row = next(c for c in mine if c['community_id'] == created['community_id'])
    assert row['my_roles'] == ['owner', 'member']
    assert row['members_count'] == 1

    response = client.get('/api/communities', headers=helpers.auth_headers(stranger))
    discover = response.json()['discover']
    row = next(c for c in discover if c['community_id'] == created['community_id'])
    assert row['is_member'] is False
    assert all(c['visibility'] == 'public' for c in discover)

    # Приватное сообщество в каталоге незнакомцу не видно
    private_cid = helpers.make_community(owner, visibility='private')
    response = client.get('/api/communities', headers=helpers.auth_headers(stranger))
    assert private_cid not in [c['community_id'] for c in response.json()['discover']]


def test_detail_roles_and_permissions(ctx):
    analyst = helpers.make_user('Аналитик')
    helpers.add_member(ctx['cid'], analyst, 'analyst')

    response = client.get(f"/api/communities/{ctx['cid']}", headers=helpers.auth_headers(ctx['owner']))
    assert response.status_code == 200
    detail = response.json()
    assert detail['my_roles'] == ['owner', 'member']
    assert set(detail['my_permissions']) == ALL_PERMISSIONS

    response = client.get(f"/api/communities/{ctx['cid']}", headers=helpers.auth_headers(analyst))
    detail = response.json()
    assert detail['my_roles'] == ['analyst']
    assert set(detail['my_permissions']) == {'analytics.view', 'data.export'}

    # Несуществующее сообщество → 404
    response = client.get('/api/communities/999999999', headers=helpers.auth_headers(ctx['owner']))
    assert response.status_code == 404


def test_update_and_archive_requires_manage(ctx):
    member = helpers.make_user('Обычный участник')
    helpers.add_member(ctx['cid'], member, 'member')

    # Владелец меняет параметры
    response = client.patch(
        f"/api/communities/{ctx['cid']}",
        headers=helpers.auth_headers(ctx['owner']),
        json={'name': 'Новое имя', 'visibility': 'public'},
    )
    assert response.status_code == 200
    assert response.json()['name'] == 'Новое имя'

    # Обычный участник не имеет community.manage
    response = client.patch(
        f"/api/communities/{ctx['cid']}",
        headers=helpers.auth_headers(member),
        json={'name': 'Чужое имя'},
    )
    assert response.status_code == 403
    assert 'community.manage' in response.json()['error']

    # Архивирование и снятие архива
    response = client.post(f"/api/communities/{ctx['cid']}/archive", headers=helpers.auth_headers(ctx['owner']))
    assert response.status_code == 200
    assert response.json()['is_archived'] is True
    response = client.post(f"/api/communities/{ctx['cid']}/unarchive", headers=helpers.auth_headers(ctx['owner']))
    assert response.json()['is_archived'] is False

    # Участнику архив запрещён
    response = client.post(f"/api/communities/{ctx['cid']}/archive", headers=helpers.auth_headers(member))
    assert response.status_code == 403


def test_permission_matrix(ctx):
    """Матрица прав ТЗ §1.4.1: модератор/аналитик/участник на типовых действиях."""
    moderator = helpers.make_user('Модератор')
    analyst = helpers.make_user('Аналитик')
    member = helpers.make_user('Участник')
    helpers.add_member(ctx['cid'], moderator, 'moderator')
    helpers.add_member(ctx['cid'], analyst, 'analyst')
    helpers.add_member(ctx['cid'], member, 'member')

    # Модератор: project.create и task.create — ок
    response = client.post(
        f"/api/communities/{ctx['cid']}/projects",
        headers=helpers.auth_headers(moderator),
        json={'name': 'Проект модератора'},
    )
    assert response.status_code == 201, response.text
    pid = response.json()['project_id']

    response = client.post(
        f'/api/projects/{pid}/tasks',
        headers=helpers.auth_headers(moderator),
        json={'title': 'Задача модератора'},
    )
    assert response.status_code == 201, response.text
    tid = response.json()['task_id']

    # Модератор: task.delete — 403
    response = client.delete(f'/api/tasks/{tid}', headers=helpers.auth_headers(moderator))
    assert response.status_code == 403
    assert 'task.delete' in response.json()['error']

    # Аналитик: data.export — ок, task.create — 403
    response = client.get(
        f"/api/communities/{ctx['cid']}/export/tasks", headers=helpers.auth_headers(analyst)
    )
    assert response.status_code == 200

    response = client.post(
        f'/api/projects/{pid}/tasks',
        headers=helpers.auth_headers(analyst),
        json={'title': 'Задача аналитика'},
    )
    assert response.status_code == 403
    assert 'task.create' in response.json()['error']

    # Участник: comment.create — ок, task.create — 403, analytics.view — 403
    response = client.post(
        f'/api/tasks/{tid}/comments',
        headers=helpers.auth_headers(member),
        json={'body': 'Комментарий участника'},
    )
    assert response.status_code == 201, response.text

    response = client.post(
        f'/api/projects/{pid}/tasks',
        headers=helpers.auth_headers(member),
        json={'title': 'Задача участника'},
    )
    assert response.status_code == 403

    response = client.get(
        f"/api/communities/{ctx['cid']}/segments", headers=helpers.auth_headers(member)
    )
    assert response.status_code == 403
    assert 'analytics.view' in response.json()['error']


def test_join_request_flow(ctx):
    applicant = helpers.make_user('Заявитель')
    rejected = helpers.make_user('Отклонённый')

    # Подача заявки → pending
    response = client.post(
        f"/api/communities/{ctx['cid']}/join",
        headers=helpers.auth_headers(applicant),
        json={'message': 'Приветите!'},
    )
    assert response.status_code == 201, response.text
    assert response.json()['status'] == 'pending'
    request_id = response.json()['request_id']

    # Повторная заявка → 409
    response = client.post(f"/api/communities/{ctx['cid']}/join", headers=helpers.auth_headers(applicant))
    assert response.status_code == 409
    assert 'Заявка уже подана' in response.json()['error']

    # Владелец видит заявку в списке
    response = client.get(
        f"/api/communities/{ctx['cid']}/join-requests", headers=helpers.auth_headers(ctx['owner'])
    )
    assert response.status_code == 200
    pending = response.json()
    assert [r['request_id'] for r in pending] == [request_id]
    assert pending[0]['display_name'] == 'Заявитель'

    # Одобрение → участник с ролью member
    response = client.post(
        f"/api/communities/{ctx['cid']}/join-requests/{request_id}/approve",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'approved'

    response = client.get(
        f"/api/communities/{ctx['cid']}/members", headers=helpers.auth_headers(ctx['owner'])
    )
    row = next(m for m in response.json() if m['user_id'] == applicant)
    assert row['status'] == 'active'
    assert 'member' in row['roles']

    # Теперь «уже участник» → 409
    response = client.post(f"/api/communities/{ctx['cid']}/join", headers=helpers.auth_headers(applicant))
    assert response.status_code == 409

    # Путь отклонения: после reject не участник, но может подать заявку снова
    response = client.post(f"/api/communities/{ctx['cid']}/join", headers=helpers.auth_headers(rejected))
    rid = response.json()['request_id']
    response = client.post(
        f"/api/communities/{ctx['cid']}/join-requests/{rid}/reject",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'rejected'

    response = client.get(
        f"/api/communities/{ctx['cid']}/members", headers=helpers.auth_headers(ctx['owner'])
    )
    assert rejected not in [m['user_id'] for m in response.json()]

    response = client.post(f"/api/communities/{ctx['cid']}/join", headers=helpers.auth_headers(rejected))
    assert response.status_code == 201
    assert response.json()['status'] == 'pending'


def test_join_policies():
    owner = helpers.make_user('Владелец Политик')
    open_cid = helpers.make_community(owner, join_policy='open')
    invite_cid = helpers.make_community(owner, join_policy='invite')

    newcomer = helpers.make_user('Вступающий')

    # open → сразу участник
    response = client.post(f'/api/communities/{open_cid}/join', headers=helpers.auth_headers(newcomer))
    assert response.status_code == 201
    assert response.json()['status'] == 'joined'
    response = client.get(f'/api/communities/{open_cid}/members', headers=helpers.auth_headers(owner))
    assert newcomer in [m['user_id'] for m in response.json()]

    # invite → 403
    response = client.post(f'/api/communities/{invite_cid}/join', headers=helpers.auth_headers(newcomer))
    assert response.status_code == 403
    assert 'приглашению' in response.json()['error']


def test_leave_and_owner_cannot_leave(ctx):
    member = helpers.make_user('Уходящий')
    helpers.add_member(ctx['cid'], member, 'member')

    response = client.post(f"/api/communities/{ctx['cid']}/leave", headers=helpers.auth_headers(member))
    assert response.status_code == 200

    response = client.get(f"/api/communities/{ctx['cid']}/members", headers=helpers.auth_headers(ctx['owner']))
    assert member not in [m['user_id'] for m in response.json()]

    # Владелец не может выйти
    response = client.post(f"/api/communities/{ctx['cid']}/leave", headers=helpers.auth_headers(ctx['owner']))
    assert response.status_code == 409
    assert 'передайте владение' in response.json()['error']


def test_role_assign_and_remove(ctx):
    member = helpers.make_user('Подчинённый')
    helpers.add_member(ctx['cid'], member, 'member')

    # Назначение роли модератора
    response = client.post(
        f"/api/communities/{ctx['cid']}/members/{member}/roles",
        headers=helpers.auth_headers(ctx['owner']),
        json={'role_code': 'moderator'},
    )
    assert response.status_code == 201
    assert 'moderator' in response.json()['roles']

    # Неизвестный код роли → 403
    response = client.post(
        f"/api/communities/{ctx['cid']}/members/{member}/roles",
        headers=helpers.auth_headers(ctx['owner']),
        json={'role_code': 'superadmin'},
    )
    assert response.status_code == 403

    # Назначение роли не-участнику → 404
    outsider = helpers.make_user('Чужак')
    response = client.post(
        f"/api/communities/{ctx['cid']}/members/{outsider}/roles",
        headers=helpers.auth_headers(ctx['owner']),
        json={'role_code': 'member'},
    )
    assert response.status_code == 404

    # У участника без roles.assign — 403
    response = client.post(
        f"/api/communities/{ctx['cid']}/members/{member}/roles",
        headers=helpers.auth_headers(member),
        json={'role_code': 'analyst'},
    )
    assert response.status_code == 403

    # Снятие роли
    response = client.delete(
        f"/api/communities/{ctx['cid']}/members/{member}/roles/moderator",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 200
    assert response.json()['roles'] == ['member']

    # Снять owner с владельца → 409
    response = client.delete(
        f"/api/communities/{ctx['cid']}/members/{ctx['owner']}/roles/owner",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 409
    assert 'владельца' in response.json()['error']


def test_remove_member(ctx):
    member = helpers.make_user('Исключаемый')
    helpers.add_member(ctx['cid'], member, 'member')

    response = client.delete(
        f"/api/communities/{ctx['cid']}/members/{member}",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 200

    # Исключённый больше не участник
    response = client.get(f"/api/communities/{ctx['cid']}", headers=helpers.auth_headers(member))
    assert response.status_code == 403

    # Владельца исключить нельзя; не-участнику — 404
    response = client.delete(
        f"/api/communities/{ctx['cid']}/members/{ctx['owner']}",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 409

    outsider = helpers.make_user('Незнакомец 2')
    response = client.delete(
        f"/api/communities/{ctx['cid']}/members/{outsider}",
        headers=helpers.auth_headers(ctx['owner']),
    )
    assert response.status_code == 404


def test_stranger_gets_403(ctx):
    """Участник другого сообщества не видит карточку (fn_is_member → 403)."""
    other = helpers.make_user('Чужеземец')
    helpers.make_community(other)

    response = client.get(f"/api/communities/{ctx['cid']}", headers=helpers.auth_headers(other))
    assert response.status_code == 403
    assert 'не участник' in response.json()['error']

    response = client.get(f"/api/communities/{ctx['cid']}/members", headers=helpers.auth_headers(other))
    assert response.status_code == 403
