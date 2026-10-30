"""Эндпоинты сообществ и участников (ФАЗА 4).

Маршруты:
- GET   /api/communities                        → {mine, discover}
- POST  /api/communities                        → создание (создатель — owner)
- GET   /api/communities/{cid}                  → карточка + мои роли и права
- PATCH /api/communities/{cid}                  → параметры (community.manage)
- POST  /api/communities/{cid}/archive|unarchive
- POST  /api/communities/{cid}/join|leave       → вступление по join_policy / выход
- GET   /api/communities/{cid}/members
- GET   /api/communities/{cid}/join-requests    → members.manage
- POST  /api/communities/{cid}/join-requests/{rid}/approve|reject
- POST  /api/communities/{cid}/members/{uid}/roles            → roles.assign
- DELETE /api/communities/{cid}/members/{uid}/roles/{role_code}
- DELETE /api/communities/{cid}/members/{uid}   → исключение (members.manage)

Порядок проверок везде одинаковый: существование → членство → право.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_community_or_404, require_member, require_permission
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.db.models import Community, CommunityMember, JoinRequest, MemberRole
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.communities import (
    CommunityCreate,
    CommunityJoinBody,
    CommunityUpdate,
    RoleAssignRequest,
)

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


def _roles_of_user(db: Session, user_id: int) -> dict[int, list[str]]:
    """role_code по всем сообществам пользователя: {community_id: [коды]}."""
    rows = db.execute(
        text(
            'SELECT mr.community_id, r.role_code FROM forway.member_roles mr '
            'JOIN forway.roles r ON r.role_id = mr.role_id '
            'WHERE mr.user_id = :uid ORDER BY r.rank DESC'
        ),
        {'uid': user_id},
    ).all()
    result: dict[int, list[str]] = {}
    for community_id, role_code in rows:
        result.setdefault(community_id, []).append(role_code)
    return result


def _activate_membership(db: Session, community_id: int, user_id: int, assigned_by: int) -> None:
    """Делает пользователя активным участником с ролью member (идемпотентно).

    Перевод status в 'active' обновляет joined_at — повторное вступление
    фиксируется как новая дата входа.
    """
    db.execute(
        text(
            "INSERT INTO forway.community_members (community_id, user_id, status) "
            "VALUES (:cid, :uid, 'active') "
            'ON CONFLICT (community_id, user_id) '
            "DO UPDATE SET status = 'active', joined_at = now()"
        ),
        {'cid': community_id, 'uid': user_id},
    )
    member_role_id = db.execute(
        text("SELECT role_id FROM forway.roles WHERE role_code = 'member'")
    ).scalar_one()
    db.execute(
        text(
            'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) '
            'VALUES (:cid, :uid, :rid, :ab) ON CONFLICT DO NOTHING'
        ),
        {'cid': community_id, 'uid': user_id, 'rid': member_role_id, 'ab': assigned_by},
    )


def _member_roles(db: Session, community_id: int, user_id: int) -> list[str]:
    rows = db.execute(
        text(
            'SELECT r.role_code FROM forway.member_roles mr '
            'JOIN forway.roles r ON r.role_id = mr.role_id '
            'WHERE mr.community_id = :cid AND mr.user_id = :uid ORDER BY r.rank DESC'
        ),
        {'cid': community_id, 'uid': user_id},
    ).all()
    return [row[0] for row in rows]


# ---------------------------------------------------------------------------
# Каталог и создание
# ---------------------------------------------------------------------------


@router.get('/communities')
def list_communities(
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Мои сообщества + публичный каталог для вступления.

    mine: сообщества с активным членством или владением.
    discover: публичные сообщества, где я не участник (is_member = false).
    """
    mine_rows = db.execute(
        text(
            'SELECT c.community_id, c.name, c.slug, c.description, c.visibility, '
            '       c.join_policy, c.is_archived, c.created_at, '
            '       (SELECT count(*) FROM forway.community_members cm '
            '        WHERE cm.community_id = c.community_id AND cm.status = \'active\') AS members_count '
            'FROM forway.communities c '
            'WHERE EXISTS (SELECT 1 FROM forway.community_members cm '
            '              WHERE cm.community_id = c.community_id AND cm.user_id = :uid '
            '                AND cm.status = \'active\') '
            '   OR c.owner_id = :uid '
            'ORDER BY c.created_at DESC, c.community_id DESC'
        ),
        {'uid': user_id},
    ).mappings().all()
    roles_map = _roles_of_user(db, user_id)
    mine = [
        {**row, 'my_roles': roles_map.get(row['community_id'], [])}
        for row in mine_rows
    ]

    discover_rows = db.execute(
        text(
            'SELECT c.community_id, c.name, c.slug, c.description, c.visibility, '
            '       c.join_policy, c.is_archived, c.created_at, '
            '       false AS is_member, '
            '       (SELECT count(*) FROM forway.community_members cm '
            '        WHERE cm.community_id = c.community_id AND cm.status = \'active\') AS members_count '
            'FROM forway.communities c '
            "WHERE c.visibility = 'public' "
            '  AND c.owner_id <> :uid '
            '  AND NOT EXISTS (SELECT 1 FROM forway.community_members cm '
            '                  WHERE cm.community_id = c.community_id AND cm.user_id = :uid '
            '                    AND cm.status = \'active\') '
            'ORDER BY members_count DESC, c.community_id'
        ),
        {'uid': user_id},
    ).mappings().all()
    return {'mine': mine, 'discover': [dict(row) for row in discover_rows]}


@router.post('/communities', status_code=201)
def create_community(
    body: CommunityCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Создание сообщества: создатель становится активным участником с ролью owner."""
    community = Community(
        owner_id=user_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
        visibility=body.visibility,
        join_policy=body.join_policy,
    )
    db.add(community)
    db.flush()  # дубликат slug ловится глобальным 409-обработчиком (unique)
    _activate_membership(db, community.community_id, user_id, assigned_by=user_id)
    owner_role_id = db.execute(
        text("SELECT role_id FROM forway.roles WHERE role_code = 'owner'")
    ).scalar_one()
    db.execute(
        text(
            'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) '
            'VALUES (:cid, :uid, :rid, :ab) ON CONFLICT DO NOTHING'
        ),
        {'cid': community.community_id, 'uid': user_id, 'rid': owner_role_id, 'ab': user_id},
    )
    db.flush()
    return {
        'community_id': community.community_id,
        'name': community.name,
        'slug': community.slug,
        'description': community.description,
        'visibility': community.visibility,
        'join_policy': community.join_policy,
        'is_archived': community.is_archived,
        'created_at': community.created_at,
        'my_roles': ['owner', 'member'],
    }


# ---------------------------------------------------------------------------
# Карточка и параметры
# ---------------------------------------------------------------------------


def _community_detail(db: Session, community: Community, user_id: int) -> dict:
    """Сериализация карточки: поля сообщества + мои роли и права."""
    perm_rows = db.execute(
        text(
            'SELECT p.permission_code, '
            '       forway.fn_has_permission(:uid, :cid, p.permission_code) AS has_it '
            'FROM forway.permissions p ORDER BY p.permission_id'
        ),
        {'uid': user_id, 'cid': community.community_id},
    ).all()
    return {
        'community_id': community.community_id,
        'owner_id': community.owner_id,
        'name': community.name,
        'slug': community.slug,
        'description': community.description,
        'visibility': community.visibility,
        'join_policy': community.join_policy,
        'is_archived': community.is_archived,
        'created_at': community.created_at,
        'my_roles': _member_roles(db, community.community_id, user_id),
        'my_permissions': [code for code, has_it in perm_rows if has_it],
    }


@router.get('/communities/{cid}')
def get_community(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Карточка сообщества с моими ролями и полным набором прав (16 кодов)."""
    community = get_community_or_404(db, cid)
    require_member(db, cid)  # чужак получает 403, а не сведения о чужом сообществе
    return _community_detail(db, community, user_id)


@router.patch('/communities/{cid}')
def update_community(
    cid: int,
    body: CommunityUpdate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Изменение параметров сообщества (community.manage)."""
    community = get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'community.manage')
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(community, field, value)
    db.flush()
    return _community_detail(db, community, user_id)


def _set_archived(cid: int, user_id: int, db: Session, archived: bool) -> dict:
    community = get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'community.manage')
    community.is_archived = archived
    db.flush()
    return {'community_id': cid, 'is_archived': archived}


@router.post('/communities/{cid}/archive')
def archive_community(cid: int, user_id: CurrentUser, db: DbRls) -> dict:
    """Архивирование сообщества (community.manage)."""
    return _set_archived(cid, user_id, db, archived=True)


@router.post('/communities/{cid}/unarchive')
def unarchive_community(cid: int, user_id: CurrentUser, db: DbRls) -> dict:
    """Снятие архива (community.manage)."""
    return _set_archived(cid, user_id, db, archived=False)


# ---------------------------------------------------------------------------
# Вступление и выход
# ---------------------------------------------------------------------------


@router.post('/communities/{cid}/join', status_code=201)
def join_community(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
    body: CommunityJoinBody | None = None,
) -> dict:
    """Вступление в сообщество согласно join_policy.

    open — сразу участник; request — заявка status=pending (повторная → 409);
    invite — только по приглашению (403). Уже участник — 409.
    """
    community = get_community_or_404(db, cid)
    if db.execute(text('SELECT forway.fn_is_member(:cid)'), {'cid': cid}).scalar():
        raise ConflictError('Вы уже участник этого сообщества')
    if community.join_policy == 'invite':
        raise ForbiddenError('Вступление только по приглашению')
    if community.join_policy == 'open':
        _activate_membership(db, cid, user_id, assigned_by=user_id)
        return {'community_id': cid, 'status': 'joined'}
    # join_policy = 'request'
    pending = db.execute(
        text(
            "SELECT request_id FROM forway.join_requests "
            'WHERE community_id = :cid AND user_id = :uid AND status = \'pending\''
        ),
        {'cid': cid, 'uid': user_id},
    ).first()
    if pending is not None:
        raise ConflictError('Заявка уже подана')
    request = JoinRequest(
        community_id=cid,
        user_id=user_id,
        message=body.message if body else None,
    )
    db.add(request)
    db.flush()
    return {'community_id': cid, 'status': 'pending', 'request_id': request.request_id}


@router.post('/communities/{cid}/leave')
def leave_community(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Выход из сообщества: строка членства удаляется (роли каскадно).

    Владелец выйти не может — сначала нужно передать владение (409).
    """
    community = get_community_or_404(db, cid)
    require_member(db, cid)
    if community.owner_id == user_id:
        raise ConflictError('Сначала передайте владение сообществом')
    db.execute(
        text('DELETE FROM forway.community_members WHERE community_id = :cid AND user_id = :uid'),
        {'cid': cid, 'uid': user_id},
    )
    return {'success': True}


# ---------------------------------------------------------------------------
# Участники, заявки, роли
# ---------------------------------------------------------------------------


@router.get('/communities/{cid}/members')
def list_members(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Список участников сообщества с ролями (нужно членство)."""
    get_community_or_404(db, cid)
    require_member(db, cid)
    rows = db.execute(
        text(
            'SELECT cm.user_id, u.display_name, cm.status, cm.joined_at, '
            '       coalesce((SELECT array_agg(r.role_code) '
            '                 FROM forway.member_roles mr '
            '                 JOIN forway.roles r ON r.role_id = mr.role_id '
            '                 WHERE mr.community_id = cm.community_id AND mr.user_id = cm.user_id), '
            "               '{}') AS roles "
            'FROM forway.community_members cm '
            'JOIN forway.users u ON u.user_id = cm.user_id '
            'WHERE cm.community_id = :cid '
            'ORDER BY cm.joined_at, cm.user_id'
        ),
        {'cid': cid},
    ).mappings().all()
    return [dict(row) for row in rows]


@router.get('/communities/{cid}/join-requests')
def list_join_requests(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Ожидающие заявки на вступление (members.manage)."""
    get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'members.manage')
    rows = db.execute(
        text(
            'SELECT jr.request_id, jr.user_id, u.display_name, jr.message, jr.created_at '
            'FROM forway.join_requests jr '
            'JOIN forway.users u ON u.user_id = jr.user_id '
            "WHERE jr.community_id = :cid AND jr.status = 'pending' "
            'ORDER BY jr.created_at, jr.request_id'
        ),
        {'cid': cid},
    ).mappings().all()
    return [dict(row) for row in rows]


def _review_join_request(
    cid: int,
    rid: int,
    user_id: int,
    db: Session,
    approve: bool,
) -> dict:
    get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'members.manage')
    request = db.get(JoinRequest, rid)
    if request is None or request.community_id != cid:
        raise NotFoundError('Заявка не найдена')
    if request.status != 'pending':
        raise ConflictError('Заявка уже рассмотрена')
    request.status = 'approved' if approve else 'rejected'
    request.reviewed_by = user_id
    request.reviewed_at = datetime.now(UTC)
    if approve:
        # Одобрение: участник с ролью member, назначенной ревьюером
        _activate_membership(db, cid, request.user_id, assigned_by=user_id)
    db.flush()
    return {'request_id': rid, 'status': request.status, 'user_id': request.user_id}


@router.post('/communities/{cid}/join-requests/{rid}/approve')
def approve_join_request(
    cid: int,
    rid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Одобрение заявки: участник становится активным членом с ролью member."""
    return _review_join_request(cid, rid, user_id, db, approve=True)


@router.post('/communities/{cid}/join-requests/{rid}/reject')
def reject_join_request(
    cid: int,
    rid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Отклонение заявки (статус rejected, членство не создаётся)."""
    return _review_join_request(cid, rid, user_id, db, approve=False)


@router.post('/communities/{cid}/members/{uid}/roles', status_code=201)
def assign_role(
    cid: int,
    uid: int,
    body: RoleAssignRequest,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Назначение роли участнику (roles.assign). Неизвестный код → 403."""
    get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'roles.assign')
    role = db.execute(
        text('SELECT role_id FROM forway.roles WHERE role_code = :code'),
        {'code': body.role_code},
    ).first()
    if role is None:
        raise ForbiddenError(f'Неизвестная роль: {body.role_code}')
    member = db.get(CommunityMember, (cid, uid))
    if member is None:
        raise NotFoundError('Пользователь не является участником сообщества')
    db.execute(
        text(
            'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) '
            'VALUES (:cid, :uid, :rid, :ab) ON CONFLICT DO NOTHING'
        ),
        {'cid': cid, 'uid': uid, 'rid': role[0], 'ab': user_id},
    )
    db.flush()
    return {'community_id': cid, 'user_id': uid, 'roles': _member_roles(db, cid, uid)}


@router.delete('/communities/{cid}/members/{uid}/roles/{role_code}')
def remove_role(
    cid: int,
    uid: int,
    role_code: str,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Снятие роли с участника (roles.assign).

    Роль owner не снимается с владельца сообщества (409).
    """
    community = get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'roles.assign')
    role = db.execute(
        text('SELECT role_id FROM forway.roles WHERE role_code = :code'),
        {'code': role_code},
    ).first()
    if role is None:
        raise ForbiddenError(f'Неизвестная роль: {role_code}')
    if role_code == 'owner' and uid == community.owner_id:
        raise ConflictError('Нельзя снять роль владельца сообщества')
    member_role = db.execute(
        select(MemberRole).where(
            MemberRole.community_id == cid,
            MemberRole.user_id == uid,
            MemberRole.role_id == role[0],
        )
    ).scalar_one_or_none()
    if member_role is None:
        raise NotFoundError('Роль не назначена этому участнику')
    db.execute(
        text(
            'DELETE FROM forway.member_roles '
            'WHERE community_id = :cid AND user_id = :uid AND role_id = :rid'
        ),
        {'cid': cid, 'uid': uid, 'rid': role[0]},
    )
    db.flush()
    return {'community_id': cid, 'user_id': uid, 'roles': _member_roles(db, cid, uid)}


@router.delete('/communities/{cid}/members/{uid}')
def remove_member(
    cid: int,
    uid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Исключение участника из сообщества (members.manage).

    Физическое удаление строки членства (роли каскадно). Владельца исключить
    нельзя (409).
    """
    community = get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'members.manage')
    if uid == community.owner_id:
        raise ConflictError('Нельзя исключить владельца сообщества')
    member = db.get(CommunityMember, (cid, uid))
    if member is None:
        raise NotFoundError('Пользователь не является участником сообщества')
    db.execute(
        text('DELETE FROM forway.community_members WHERE community_id = :cid AND user_id = :uid'),
        {'cid': cid, 'uid': uid},
    )
    return {'success': True}
