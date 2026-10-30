"""Эндпоинты идей и голосований (ФАЗА 6).

- GET   /api/communities/{cid}/ideas  → лента с подсчётом голосов и моим голосом
- POST  /api/communities/{cid}/ideas  → предложение (idea.create)
- POST  /api/ideas/{iid}/vote         → голос (vote.cast); повтор → 409
- PATCH /api/ideas/{iid}/status       → смена статуса (project.create — право
                                        idea.manage в матрице ТЗ отсутствует)

Один голос пользователя на идею (unique (idea_id, user_id)); дубликат ловим
явной проверкой до INSERT, чтобы дать понятное сообщение.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_member, require_permission
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import Idea, Vote
from app.db.session import get_current_user_id, get_db_rls
from app.schemas.ideas import IdeaCreate, IdeaStatusUpdate, VoteRequest

router = APIRouter()

DbRls = Annotated[Session, Depends(get_db_rls)]
CurrentUser = Annotated[int, Depends(get_current_user_id)]


def get_idea_or_404(db: Session, idea_id: int) -> Idea:
    """Идея по id; с учётом RLS чужая идея выглядит как отсутствующая."""
    idea = db.get(Idea, idea_id)
    if idea is None:
        raise NotFoundError('Идея не найдена')
    return idea


def _vote_counts(db: Session, idea_id: int, user_id: int) -> dict:
    row = db.execute(
        text(
            'SELECT (SELECT count(*) FROM forway.votes WHERE idea_id = :iid AND value = 1) AS votes_up, '
            '       (SELECT count(*) FROM forway.votes WHERE idea_id = :iid AND value = -1) AS votes_down, '
            '       (SELECT coalesce(sum(value), 0) FROM forway.votes WHERE idea_id = :iid) AS rating, '
            '       (SELECT coalesce(max(value), 0) FROM forway.votes WHERE idea_id = :iid AND user_id = :uid) AS my_vote'
        ),
        {'iid': idea_id, 'uid': user_id},
    ).mappings().one()
    return dict(row)


@router.get('/communities/{cid}/ideas')
def list_ideas(
    cid: int,
    user_id: CurrentUser,
    db: DbRls,
) -> list[dict]:
    """Идеи сообщества: автор, счётчики голосов, рейтинг и мой голос (0 — не голосовал)."""
    require_member(db, cid)
    rows = db.execute(
        text(
            'SELECT i.idea_id, i.title, i.description, i.status, i.voting_deadline, i.created_at, '
            '       i.author_id, u.display_name AS author_name, '
            '       (SELECT count(*) FROM forway.votes v WHERE v.idea_id = i.idea_id AND v.value = 1) AS votes_up, '
            '       (SELECT count(*) FROM forway.votes v WHERE v.idea_id = i.idea_id AND v.value = -1) AS votes_down, '
            '       (SELECT coalesce(sum(v.value), 0) FROM forway.votes v WHERE v.idea_id = i.idea_id) AS rating, '
            '       (SELECT coalesce(max(v.value), 0) FROM forway.votes v '
            '        WHERE v.idea_id = i.idea_id AND v.user_id = :uid) AS my_vote '
            'FROM forway.ideas i '
            'JOIN forway.users u ON u.user_id = i.author_id '
            'WHERE i.community_id = :cid '
            'ORDER BY i.created_at DESC, i.idea_id DESC'
        ),
        {'cid': cid, 'uid': user_id},
    ).mappings().all()
    return [
        {
            'idea_id': row['idea_id'],
            'title': row['title'],
            'description': row['description'],
            'status': row['status'],
            'voting_deadline': row['voting_deadline'],
            'created_at': row['created_at'],
            'author': {'user_id': row['author_id'], 'display_name': row['author_name']},
            'votes_up': row['votes_up'],
            'votes_down': row['votes_down'],
            'rating': row['rating'],
            'my_vote': row['my_vote'],
        }
        for row in rows
    ]


@router.post('/communities/{cid}/ideas', status_code=201)
def create_idea(
    cid: int,
    body: IdeaCreate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Предложение идеи (idea.create); автор — текущий пользователь."""
    require_member(db, cid)
    require_permission(db, user_id, cid, 'idea.create')
    idea = Idea(
        community_id=cid,
        author_id=user_id,
        title=body.title,
        description=body.description,
        status=body.status,
        voting_deadline=body.voting_deadline,
    )
    db.add(idea)
    db.flush()
    db.refresh(idea)
    counts = _vote_counts(db, idea.idea_id, user_id)
    return {
        'idea_id': idea.idea_id,
        'title': idea.title,
        'description': idea.description,
        'status': idea.status,
        'voting_deadline': idea.voting_deadline,
        'created_at': idea.created_at,
        'author': {'user_id': user_id, 'display_name': _display_name(db, user_id)},
        **counts,
    }


@router.post('/ideas/{iid}/vote')
def vote_for_idea(
    iid: int,
    body: VoteRequest,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Голос за/против идеи (vote.cast). Повторный голос → 409.

    Ответ — актуальные счётчики: votes_up, votes_down, rating, my_vote.
    """
    idea = get_idea_or_404(db, iid)
    require_member(db, idea.community_id)
    require_permission(db, user_id, idea.community_id, 'vote.cast')
    already = db.execute(
        text('SELECT 1 FROM forway.votes WHERE idea_id = :iid AND user_id = :uid'),
        {'iid': iid, 'uid': user_id},
    ).first()
    if already is not None:
        raise ConflictError('Вы уже голосовали по этой идее')
    db.add(Vote(idea_id=iid, user_id=user_id, value=body.value))
    db.flush()
    return {'idea_id': iid, **_vote_counts(db, iid, user_id)}


@router.patch('/ideas/{iid}/status')
def update_idea_status(
    iid: int,
    body: IdeaStatusUpdate,
    user_id: CurrentUser,
    db: DbRls,
) -> dict:
    """Смена статуса идеи (project.create — модератор и выше)."""
    idea = get_idea_or_404(db, iid)
    require_member(db, idea.community_id)
    require_permission(db, user_id, idea.community_id, 'project.create')
    idea.status = body.status
    db.flush()
    return {'idea_id': iid, 'status': idea.status}


def _display_name(db: Session, user_id: int) -> str:
    return db.execute(
        text('SELECT display_name FROM forway.users WHERE user_id = :uid'),
        {'uid': user_id},
    ).scalar_one()
