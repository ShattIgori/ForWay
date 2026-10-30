"""Тесты ФАЗЫ 7: активность, аналитика (health/segments/progress), экспорт CSV/XLSX."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import helpers
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


@pytest.fixture()
def ctx():
    """Сообщество с владельцем, аналитиком и набором активности."""
    owner = helpers.make_user('Владелец Аналитики')
    analyst = helpers.make_user('Аналитик')
    member = helpers.make_user('Активный участник')
    cid = helpers.make_community(owner)
    helpers.add_member(cid, analyst, 'analyst')
    helpers.add_member(cid, member, 'member')

    pid = client.post(
        f'/api/communities/{cid}/projects',
        headers=helpers.auth_headers(owner),
        json={'name': 'Проект для аналитики'},
    ).json()['project_id']

    # Активность: задача + комментарий + чат + идея + голос + событие
    tid = client.post(
        f'/api/projects/{pid}/tasks',
        headers=helpers.auth_headers(owner),
        json={'title': 'Задача для активности', 'assignee_id': member},
    ).json()['task_id']
    client.post(f'/api/tasks/{tid}/comments', headers=helpers.auth_headers(member), json={'body': 'Ок'})
    client.post(f'/api/communities/{cid}/chat', headers=helpers.auth_headers(member), json={'body': 'Всем привет'})
    iid = client.post(
        f'/api/communities/{cid}/ideas', headers=helpers.auth_headers(member), json={'title': 'Идея'}
    ).json()['idea_id']
    client.post(f'/api/ideas/{iid}/vote', headers=helpers.auth_headers(member), json={'value': 1})
    client.post(
        f'/api/communities/{cid}/events',
        headers=helpers.auth_headers(owner),
        json={
            'title': 'Событие',
            'starts_at': '2026-05-01T10:00:00Z',
            'ends_at': '2026-05-01T11:00:00Z',
        },
    )

    return {'owner': owner, 'analyst': analyst, 'member': member, 'cid': cid, 'pid': pid, 'tid': tid}


def test_activity_feed(ctx):
    response = client.get(
        f"/api/communities/{ctx['cid']}/activity", headers=helpers.auth_headers(ctx['owner'])
    )
    assert response.status_code == 200
    actions = {a['action_type'] for a in response.json()}
    assert {'task_created', 'comment_added', 'chat_message', 'idea_created', 'vote_cast', 'event_created'} <= actions

    # Пользователь и детали присутствуют (reporter задачи — владелец)
    task_row = next(a for a in response.json() if a['action_type'] == 'task_created')
    assert task_row['user']['user_id'] == ctx['owner']
    assert task_row['entity_type'] == 'tasks'

    # Аналитик не имеет доступа к ленте (нет отдельного права — только членство; ок 200)
    response = client.get(
        f"/api/communities/{ctx['cid']}/activity", headers=helpers.auth_headers(ctx['analyst'])
    )
    assert response.status_code == 200

    # Чужак → 403
    stranger = helpers.make_user('Незнакомец Аналитики')
    response = client.get(
        f"/api/communities/{ctx['cid']}/activity", headers=helpers.auth_headers(stranger)
    )
    assert response.status_code == 403


def test_health_recalc_and_history(ctx):
    # Участник без analytics.view — 403
    response = client.post(
        f"/api/communities/{ctx['cid']}/health/recalc", headers=helpers.auth_headers(ctx['member'])
    )
    assert response.status_code == 403
    assert 'analytics.view' in response.json()['error']

    # Аналитик пересчитывает здоровье
    response = client.post(
        f"/api/communities/{ctx['cid']}/health/recalc", headers=helpers.auth_headers(ctx['analyst'])
    )
    assert response.status_code == 200, response.text
    latest = response.json()['latest']
    assert 0 <= float(latest['health_index']) <= 100
    assert latest['members_total'] >= 3
    assert latest['period_start'] and latest['period_end']

    # Повторный пересчёт за тот же период — upsert, история остаётся из одной строки
    response = client.post(
        f"/api/communities/{ctx['cid']}/health/recalc", headers=helpers.auth_headers(ctx['owner'])
    )
    assert response.status_code == 200

    response = client.get(
        f"/api/communities/{ctx['cid']}/health", headers=helpers.auth_headers(ctx['analyst'])
    )
    assert response.status_code == 200
    health = response.json()
    assert health['latest'] is not None
    assert len(health['history']) == 1
    assert health['history'][0]['metric_id'] == health['latest']['metric_id']


def test_segments_and_progress(ctx):
    # Сегменты: участники с полями сегментации (значения представления — русские)
    response = client.get(
        f"/api/communities/{ctx['cid']}/segments", headers=helpers.auth_headers(ctx['analyst'])
    )
    assert response.status_code == 200
    segments = response.json()
    assert len(segments) == 3
    row = next(s for s in segments if s['user_id'] == ctx['member'])
    assert row['segment'] in {'Ядро', 'Активный', 'Наблюдатель', 'Неактивный'}
    assert row['churn_risk'] in {'Высокий', 'Средний', 'Низкий'}

    # Прогресс проектов: задача не выполнена
    response = client.get(
        f"/api/communities/{ctx['cid']}/progress", headers=helpers.auth_headers(ctx['owner'])
    )
    assert response.status_code == 200
    row = next(p for p in response.json() if p['project_id'] == ctx['pid'])
    assert row['tasks_total'] == 1 and row['tasks_done'] == 0
    assert float(row['done_percent']) == 0.0

    # Выполняем задачу → прогресс 100%
    client.patch(
        f"/api/tasks/{ctx['tid']}", headers=helpers.auth_headers(ctx['member']), json={'status': 'done'}
    )
    response = client.get(
        f"/api/communities/{ctx['cid']}/progress", headers=helpers.auth_headers(ctx['owner'])
    )
    row = next(p for p in response.json() if p['project_id'] == ctx['pid'])
    assert row['tasks_done'] == 1
    assert float(row['done_percent']) == 100.0

    # Участник без analytics.view — 403
    response = client.get(
        f"/api/communities/{ctx['cid']}/segments", headers=helpers.auth_headers(ctx['member'])
    )
    assert response.status_code == 403


def test_export_csv(ctx):
    owner, cid = ctx['owner'], ctx['cid']

    response = client.get(
        f'/api/communities/{cid}/export/tasks', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 200, response.text
    assert response.headers['content-type'].startswith('text/csv')
    assert 'forway-tasks-' in response.headers['content-disposition']
    assert response.headers['content-disposition'].endswith('.csv"')

    # CSV: BOM + русские заголовки + строка на задачу
    content = response.content
    assert content.startswith(b'\xef\xbb\xbf')
    lines = content.decode('utf-8-sig').splitlines()
    headers_row = lines[0].split(',')
    assert headers_row[:5] == ['id', 'проект', 'название', 'статус', 'приоритет']
    assert len(lines) == 2  # заголовок + одна задача
    assert 'Задача для активности' in lines[1]

    # Запись в exports: верный пользователь, тип, формат, число строк
    db = SessionLocal()
    try:
        row = db.execute(
            text(
                'SELECT user_id, export_type, file_format, rows_count FROM forway.exports '
                'WHERE community_id = :cid ORDER BY export_id DESC LIMIT 1'
            ),
            {'cid': cid},
        ).mappings().one()
        assert row['user_id'] == owner
        assert row['export_type'] == 'tasks'
        assert row['file_format'] == 'csv'
        assert row['rows_count'] == 1
    finally:
        db.close()


def test_export_xlsx_and_other_types(ctx):
    owner, cid = ctx['owner'], ctx['cid']

    # XLSX: сигнатура ZIP (PK\x03\x04) и верный media type
    response = client.get(
        f'/api/communities/{cid}/export/tasks?format=xlsx', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 200, response.text
    assert response.content[:4] == b'PK\x03\x04'
    assert (
        response.headers['content-type']
        == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

    # members: заголовок + строки по числу участников (владелец, аналитик, участник)
    response = client.get(
        f'/api/communities/{cid}/export/members', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 200
    lines = response.content.decode('utf-8-sig').splitlines()
    assert lines[0].startswith('id,имя,статус')
    assert len(lines) == 4

    # activity: есть активность сообщества
    response = client.get(
        f'/api/communities/{cid}/export/activity', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 200
    lines = response.content.decode('utf-8-sig').splitlines()
    assert len(lines) > 1

    # health: сначала пересчёт, затем экспорт одной строки метрик
    client.post(f'/api/communities/{cid}/health/recalc', headers=helpers.auth_headers(owner))
    response = client.get(
        f'/api/communities/{cid}/export/health', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 200
    lines = response.content.decode('utf-8-sig').splitlines()
    assert len(lines) == 2
    assert 'индекс' in lines[0]

    # Неизвестный тип/формат → 422
    response = client.get(
        f'/api/communities/{cid}/export/unknown', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 422
    response = client.get(
        f'/api/communities/{cid}/export/tasks?format=pdf', headers=helpers.auth_headers(owner)
    )
    assert response.status_code == 422

    # Участник без data.export — 403 (аналитику можно)
    response = client.get(
        f'/api/communities/{cid}/export/tasks', headers=helpers.auth_headers(ctx['member'])
    )
    assert response.status_code == 403
    assert 'data.export' in response.json()['error']
