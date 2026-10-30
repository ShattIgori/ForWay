"""Общие хелперы доменных тестов (ФАЗЫ 4–7).

Пользователи и членство создаются напрямую через SessionLocal: таблицы
users/communities/community_members/member_roles/roles политиками RLS не
покрыты. Авторизация в API — через create_access_token (без входа по паролю,
чтобы не задевать rate limiter логина).

Очистка (helpers.cleanup) учитывает порядок FK и RLS:
1. для каждого созданного пользователя удаляем принадлежащие ему сообщества
   (предварительно задачи и проекты — в транзакции с app.user_id владельца,
   т.к. projects/tasks покрыты RLS);
2. удаляем самих пользователей (сообщества к этому моменту уже удалены,
   ссылки из activity_log и exports — ON DELETE SET NULL).
"""

import uuid

from sqlalchemy import text

from app.core import security
from app.db.session import SessionLocal

CREATED_USER_IDS: list[int] = []


def unique(prefix: str) -> str:
    return f'{prefix}-{uuid.uuid4().hex[:12]}'


def make_user(display_name: str = 'Тестовый Участник') -> int:
    """Новый пользователь с уникальным email; id вносится в реестр очистки."""
    db = SessionLocal()
    try:
        uid = db.execute(
            text(
                'INSERT INTO forway.users (email, password_hash, display_name) '
                'VALUES (:email, :ph, :name) RETURNING user_id'
            ),
            {
                'email': f'test-{uuid.uuid4().hex}@example.com',
                'ph': security.hash_password('Passw0rd123'),
                'name': display_name,
            },
        ).scalar_one()
        db.commit()
        CREATED_USER_IDS.append(uid)
        return uid
    finally:
        db.close()


def auth_headers(user_id: int) -> dict:
    """Заголовки авторизации по id пользователя (access JWT)."""
    return {'Authorization': f'Bearer {security.create_access_token(user_id)}'}


def make_community(
    owner_id: int,
    *,
    name: str | None = None,
    slug: str | None = None,
    visibility: str = 'private',
    join_policy: str = 'request',
) -> int:
    """Сообщество с активным владельцем и ролью owner (эквивалент API create)."""
    db = SessionLocal()
    try:
        cid = db.execute(
            text(
                'INSERT INTO forway.communities (owner_id, name, slug, visibility, join_policy) '
                'VALUES (:owner, :name, :slug, :vis, :jp) RETURNING community_id'
            ),
            {
                'owner': owner_id,
                'name': name or unique('Сообщество'),
                'slug': slug or unique('slug'),
                'vis': visibility,
                'jp': join_policy,
            },
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO forway.community_members (community_id, user_id, status) "
                'VALUES (:cid, :uid, \'active\') ON CONFLICT DO NOTHING'
            ),
            {'cid': cid, 'uid': owner_id},
        )
        db.execute(
            text(
                'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) '
                "SELECT :cid, :uid, role_id, :uid FROM forway.roles WHERE role_code IN ('owner', 'member') "
                'ON CONFLICT DO NOTHING'
            ),
            {'cid': cid, 'uid': owner_id},
        )
        db.commit()
        return cid
    finally:
        db.close()


def add_member(community_id: int, user_id: int, *role_codes: str) -> None:
    """Активное членство + роли по кодам (напрямую в БД, без RLS-таблиц)."""
    db = SessionLocal()
    try:
        db.execute(
            text(
                "INSERT INTO forway.community_members (community_id, user_id, status) "
                'VALUES (:cid, :uid, \'active\') ON CONFLICT (community_id, user_id) '
                "DO UPDATE SET status = 'active'"
            ),
            {'cid': community_id, 'uid': user_id},
        )
        for code in role_codes:
            db.execute(
                text(
                    'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) '
                    'SELECT :cid, :uid, role_id, :uid FROM forway.roles WHERE role_code = :code '
                    'ON CONFLICT DO NOTHING'
                ),
                {'cid': community_id, 'uid': user_id, 'code': code},
            )
        db.commit()
    finally:
        db.close()


def cleanup() -> None:
    """Удаление созданных тестовых данных в порядке, учитывающем FK и RLS."""
    if not CREATED_USER_IDS:
        return
    # 1) сообщества созданных пользователей (включая созданные через API)
    for uid in list(CREATED_USER_IDS):
        db = SessionLocal()
        try:
            db.execute(text(f"SET LOCAL app.user_id = '{uid}'"))
            community_ids = db.execute(
                text('SELECT community_id FROM forway.communities WHERE owner_id = :uid'),
                {'uid': uid},
            ).scalars().all()
            for cid in community_ids:
                db.execute(
                    text(
                        'DELETE FROM forway.tasks WHERE project_id IN '
                        '(SELECT project_id FROM forway.projects WHERE community_id = :cid)'
                    ),
                    {'cid': cid},
                )
                db.execute(text('DELETE FROM forway.projects WHERE community_id = :cid'), {'cid': cid})
                db.execute(text('DELETE FROM forway.communities WHERE community_id = :cid'), {'cid': cid})
            db.commit()
        finally:
            db.close()
    # 2) сами пользователи (ссылки из activity_log/exports — ON DELETE SET NULL)
    db = SessionLocal()
    try:
        for uid in list(CREATED_USER_IDS):
            db.execute(text('DELETE FROM forway.users WHERE user_id = :uid'), {'uid': uid})
        db.commit()
    finally:
        CREATED_USER_IDS.clear()
        db.close()
