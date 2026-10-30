"""Эндпоинты чата сообщества (ФАЗА 6).

- GET    /api/communities/{cid}/chat/messages?after_id=0&limit=50 → последние limit (id > after_id, по возрастанию id)
- POST   /api/communities/{cid}/chat                               → отправка (chat.write)
- DELETE /api/communities/{cid}/chat/{mid}                         → автор ИЛИ chat.moderate, идемпотентно

Удалённые сообщения остаются в ленте с body = null (is_deleted = true).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_community_or_404, require_member, require_permission
from app.core.exceptions import NotFoundError
from app.db.models import ChatMessage
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.chat import ChatMessageCreate

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


@router.get('/communities/{cid}/chat/messages')
def list_messages(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
    after_id: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict]:
    """Последние limit сообщений с id > after_id, по возрастанию id (polling)."""
    get_community_or_404(db, cid)
    require_member(db, cid)
    rows = db.execute(
        text(
            'SELECT m.message_id, m.author_id, u.display_name AS author_name, '
            '       m.body, m.is_deleted, m.reply_to_id, m.created_at '
            'FROM forway.chat_messages m '
            'JOIN forway.users u ON u.user_id = m.author_id '
            'WHERE m.community_id = :cid AND m.message_id > :after '
            'ORDER BY m.message_id DESC LIMIT :limit'
        ),
        {'cid': cid, 'after': after_id, 'limit': limit},
    ).mappings().all()
    items = []
    for row in reversed(rows):
        items.append(
            {
                'message_id': row['message_id'],
                'author': {'user_id': row['author_id'], 'display_name': row['author_name']},
                'body': None if row['is_deleted'] else row['body'],
                'is_deleted': row['is_deleted'],
                'reply_to_id': row['reply_to_id'],
                'created_at': row['created_at'],
            }
        )
    return items


@router.post('/communities/{cid}/chat', status_code=201)
def send_message(
    cid: int,
    body: ChatMessageCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Отправка сообщения в чат (chat.write). Активность пишет триггер."""
    get_community_or_404(db, cid)
    require_member(db, cid)
    require_permission(db, user_id, cid, 'chat.write')
    if body.reply_to_id is not None:
        reply = db.get(ChatMessage, body.reply_to_id)
        if reply is None or reply.community_id != cid:
            raise NotFoundError('Сообщение для ответа не найдено')
    message = ChatMessage(
        community_id=cid,
        author_id=user_id,
        body=body.body,
        reply_to_id=body.reply_to_id,
    )
    db.add(message)
    db.flush()
    db.refresh(message)
    return {
        'message_id': message.message_id,
        'body': message.body,
        'reply_to_id': message.reply_to_id,
        'created_at': message.created_at,
    }


@router.delete('/communities/{cid}/chat/{mid}')
def delete_message(
    cid: int,
    mid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Пометка сообщения удалённым: автор ИЛИ обладатель chat.moderate.

    Идемпотентно: повторный вызов уже удалённого сообщения — успех.
    """
    get_community_or_404(db, cid)
    require_member(db, cid)
    message = db.get(ChatMessage, mid)
    if message is None or message.community_id != cid:
        raise NotFoundError('Сообщение не найдено')
    if message.author_id != user_id:
        require_permission(db, user_id, cid, 'chat.moderate')
    if not message.is_deleted:
        message.is_deleted = True
        db.flush()
    return {'success': True}
