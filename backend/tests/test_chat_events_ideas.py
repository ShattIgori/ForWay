"""Тесты ФАЗЫ 6: чат, события, идеи и голосования."""

import pytest
from fastapi.testclient import TestClient

import helpers
from app.main import app

client = TestClient(app)


@pytest.fixture()
def ctx():
    owner = helpers.make_user('Владелец Чата')
    cid = helpers.make_community(owner)
    member = helpers.make_user('Писарь')
    helpers.add_member(cid, member, 'member')
    return {'owner': owner, 'cid': cid, 'member': member}


def test_chat_flow(ctx):
    owner, member, cid = ctx['owner'], ctx['member'], ctx['cid']

    # Отправка → 201
    response = client.post(
        f'/api/communities/{cid}/chat', headers=helpers.auth_headers(member), json={'body': 'Привет!'}
    )
    assert response.status_code == 201, response.text
    first_id = response.json()['message_id']

    # Ответ на сообщение
    response = client.post(
        f'/api/communities/{cid}/chat',
        headers=helpers.auth_headers(owner),
        json={'body': 'И тебе привет', 'reply_to_id': first_id},
    )
    assert response.status_code == 201
    second_id = response.json()['message_id']

    # Лента: по возрастанию id; polling через after_id
    response = client.get(f'/api/communities/{cid}/chat/messages', headers=helpers.auth_headers(member))
    assert response.status_code == 200
    messages = response.json()
    assert [m['message_id'] for m in messages] == [first_id, second_id]
    assert messages[1]['reply_to_id'] == first_id
    assert messages[0]['author']['display_name'] == 'Писарь'

    response = client.get(
        f'/api/communities/{cid}/chat/messages?after_id={first_id}',
        headers=helpers.auth_headers(member),
    )
    assert [m['message_id'] for m in response.json()] == [second_id]

    # Ответ на несуществующее сообщение → 404
    response = client.post(
        f'/api/communities/{cid}/chat',
        headers=helpers.auth_headers(member),
        json={'body': 'В никуда', 'reply_to_id': 999999999},
    )
    assert response.status_code == 404

    # Чужаку (не автор, без chat.moderate) удаление запрещено
    bystander = helpers.make_user('Наблюдатель чата')
    helpers.add_member(cid, bystander, 'member')
    response = client.delete(
        f'/api/communities/{cid}/chat/{first_id}', headers=helpers.auth_headers(bystander)
    )
    assert response.status_code == 403
    assert 'chat.moderate' in response.json()['error']

    # Автор удаляет своё — ок и идемпотентно
    response = client.delete(
        f'/api/communities/{cid}/chat/{first_id}', headers=helpers.auth_headers(member)
    )
    assert response.status_code == 200
    response = client.delete(
        f'/api/communities/{cid}/chat/{first_id}', headers=helpers.auth_headers(member)
    )
    assert response.status_code == 200

    # Удалённое сообщение остаётся в ленте с body = null
    response = client.get(f'/api/communities/{cid}/chat/messages', headers=helpers.auth_headers(member))
    deleted = next(m for m in response.json() if m['message_id'] == first_id)
    assert deleted['is_deleted'] is True
    assert deleted['body'] is None

    # Модератор удаляет чужое сообщение
    moderator = helpers.make_user('Чат-модератор')
    helpers.add_member(cid, moderator, 'moderator')
    response = client.delete(
        f'/api/communities/{cid}/chat/{second_id}', headers=helpers.auth_headers(moderator)
    )
    assert response.status_code == 200


def test_events(ctx):
    owner, member, cid = ctx['owner'], ctx['member'], ctx['cid']

    starts = '2026-03-01T10:00:00Z'
    ends = '2026-03-01T12:00:00Z'

    # Создание → 201 (creator — текущий)
    response = client.post(
        f'/api/communities/{cid}/events',
        headers=helpers.auth_headers(owner),
        json={'title': 'Встреча', 'location': 'Офис', 'starts_at': starts, 'ends_at': ends},
    )
    assert response.status_code == 201, response.text
    event = response.json()
    eid = event['event_id']
    assert event['creator']['user_id'] == owner

    # Лента событий
    response = client.get(f'/api/communities/{cid}/events', headers=helpers.auth_headers(member))
    assert [e['event_id'] for e in response.json()] == [eid]

    # CHECK ends_at >= starts_at → 422
    response = client.post(
        f'/api/communities/{cid}/events',
        headers=helpers.auth_headers(owner),
        json={'title': 'Перевёрнутые даты', 'starts_at': ends, 'ends_at': starts},
    )
    assert response.status_code == 422

    # Карточка: участнику без event.manage — 403, владельцу — ок
    response = client.get(f'/api/events/{eid}', headers=helpers.auth_headers(member))
    assert response.status_code == 403
    assert 'event.manage' in response.json()['error']

    response = client.get(f'/api/events/{eid}', headers=helpers.auth_headers(owner))
    assert response.status_code == 200

    # PATCH
    response = client.patch(
        f'/api/events/{eid}',
        headers=helpers.auth_headers(owner),
        json={'title': 'Встреча (перенос)', 'ends_at': '2026-03-01T13:00:00Z'},
    )
    assert response.status_code == 200
    assert response.json()['title'] == 'Встреча (перенос)'

    # DELETE
    response = client.delete(f'/api/events/{eid}', headers=helpers.auth_headers(owner))
    assert response.status_code == 200
    response = client.get(f'/api/events/{eid}', headers=helpers.auth_headers(owner))
    assert response.status_code == 404


def test_ideas_and_votes(ctx):
    owner, member, cid = ctx['owner'], ctx['member'], ctx['cid']
    voter = helpers.make_user('Голосующий')
    helpers.add_member(cid, voter, 'member')

    # Создание идеи → 201, статус по умолчанию voting
    response = client.post(
        f'/api/communities/{cid}/ideas',
        headers=helpers.auth_headers(member),
        json={'title': 'Идея улучшения', 'description': 'Сделать классно'},
    )
    assert response.status_code == 201, response.text
    idea = response.json()
    iid = idea['idea_id']
    assert idea['status'] == 'voting'
    assert idea['votes_up'] == 0 and idea['rating'] == 0 and idea['my_vote'] == 0

    # Голос «за»
    response = client.post(
        f'/api/ideas/{iid}/vote', headers=helpers.auth_headers(voter), json={'value': 1}
    )
    assert response.status_code == 200, response.text
    counts = response.json()
    assert counts['votes_up'] == 1 and counts['votes_down'] == 0
    assert counts['rating'] == 1 and counts['my_vote'] == 1

    # Повторный голос → 409
    response = client.post(
        f'/api/ideas/{iid}/vote', headers=helpers.auth_headers(voter), json={'value': -1}
    )
    assert response.status_code == 409
    assert 'Вы уже голосовали по этой идее' in response.json()['error']

    # Второй голосующий «против»: счётчики и рейтинг корректны
    other = helpers.make_user('Контр-голос')
    helpers.add_member(cid, other, 'member')
    response = client.post(
        f'/api/ideas/{iid}/vote', headers=helpers.auth_headers(other), json={'value': -1}
    )
    assert response.status_code == 200
    assert response.json()['votes_down'] == 1
    assert response.json()['rating'] == 0

    # Лента идей: my_vote зависит от пользователя
    response = client.get(f'/api/communities/{cid}/ideas', headers=helpers.auth_headers(voter))
    row = next(i for i in response.json() if i['idea_id'] == iid)
    assert row['votes_up'] == 1 and row['votes_down'] == 1 and row['rating'] == 0
    assert row['my_vote'] == 1
    assert row['author']['user_id'] == member

    # Смена статуса: модератор (project.create) — ок, участник — 403
    moderator = helpers.make_user('Модератор идей')
    helpers.add_member(cid, moderator, 'moderator')
    response = client.patch(
        f'/api/ideas/{iid}/status', headers=helpers.auth_headers(moderator), json={'status': 'accepted'}
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'accepted'

    response = client.patch(
        f'/api/ideas/{iid}/status', headers=helpers.auth_headers(member), json={'status': 'rejected'}
    )
    assert response.status_code == 403

    # Чужая идея → 404 (RLS)
    stranger = helpers.make_user('Незнакомец Идей')
    response = client.post(
        f'/api/ideas/{iid}/vote', headers=helpers.auth_headers(stranger), json={'value': 1}
    )
    assert response.status_code == 404
