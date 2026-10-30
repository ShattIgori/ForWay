"""ORM-модели схемы forway (все 21 таблица), SQLAlchemy 2.0 typed mapped style.

Структура повторяет db/01_schema.sql строго: имена таблиц/колонок, типы,
дефолты и ограничения. Схема создаётся скриптами db/*.sql — поэтому НИГДЕ
не вызывается Base.metadata.create_all, а у перечислений create_type=False
(типы task_status/task_priority уже существуют в базе).

Связанные представления (v_project_progress, v_member_segments) здесь не
отображены — это VIEW, к ним обращаемся через text() при необходимости.
"""

import enum
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# ---------------------------------------------------------------------------
# Перечисления домена
# ---------------------------------------------------------------------------


class TaskStatus(str, enum.Enum):
    """Статус задачи (соответствует ENUM task_status в базе)."""

    todo = 'todo'
    in_progress = 'in_progress'
    review = 'review'
    done = 'done'


class TaskPriority(str, enum.Enum):
    """Приоритет задачи (соответствует ENUM task_priority в базе)."""

    low = 'low'
    medium = 'medium'
    high = 'high'
    critical = 'critical'


TaskStatusType = sa.Enum(
    TaskStatus,
    name='task_status',
    native_enum=True,
    create_type=False,
    values_callable=lambda e: [m.value for m in e],
)
TaskPriorityType = sa.Enum(
    TaskPriority,
    name='task_priority',
    native_enum=True,
    create_type=False,
    values_callable=lambda e: [m.value for m in e],
)


# ---------------------------------------------------------------------------
# Пользователи, 2FA, сессии
# ---------------------------------------------------------------------------


class User(Base):
    """Пользователь платформы (таблица users)."""

    __tablename__ = 'users'

    user_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(sa.String(254))
    password_hash: Mapped[str] = mapped_column(sa.String(255))
    display_name: Mapped[str] = mapped_column(sa.String(100))
    avatar_url: Mapped[str | None] = mapped_column(sa.String(500))
    is_active: Mapped[bool] = mapped_column(server_default=sa.true(), default=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    __table_args__ = (
        sa.CheckConstraint(
            r"email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'", name='chk_users_email'
        ),
        sa.Index('ux_users_email', sa.func.lower(email), unique=True),
    )

    two_fa_settings: Mapped['User2FASettings | None'] = relationship(
        back_populates='user', uselist=False, cascade='all, delete-orphan'
    )
    sessions: Mapped[list['UserSession']] = relationship(
        back_populates='user', cascade='all, delete-orphan'
    )
    owned_communities: Mapped[list['Community']] = relationship(back_populates='owner')


class User2FASettings(Base):
    """Настройки двухфакторной аутентификации (user_2fa_settings, 1:1 к users)."""

    __tablename__ = 'user_2fa_settings'

    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='CASCADE'), primary_key=True
    )
    totp_secret_enc: Mapped[bytes] = mapped_column(sa.LargeBinary)
    is_enabled: Mapped[bool] = mapped_column(server_default=sa.false(), default=False)
    backup_codes_hash: Mapped[list[str] | None] = mapped_column(sa.ARRAY(sa.Text()))
    enabled_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates='two_fa_settings')


class UserSession(Base):
    """Сессия пользователя: хранится только SHA-256 хеш refresh-токена."""

    __tablename__ = 'user_sessions'
    __table_args__ = (
        sa.CheckConstraint('expires_at > created_at', name='chk_sessions_expires'),
    )

    session_id: Mapped[UUID] = mapped_column(
        postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.func.gen_random_uuid()
    )
    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='CASCADE')
    )
    refresh_token_hash: Mapped[str] = mapped_column(sa.CHAR(64), unique=True)
    ip_address: Mapped[str | None] = mapped_column(postgresql.INET)
    user_agent: Mapped[str | None] = mapped_column(sa.String(300))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates='sessions')


# ---------------------------------------------------------------------------
# Сообщества, роли, членство
# ---------------------------------------------------------------------------


class Community(Base):
    """Сообщество (communities)."""

    __tablename__ = 'communities'
    __table_args__ = (
        sa.CheckConstraint("visibility IN ('public', 'private')", name='chk_communities_visibility'),
        sa.CheckConstraint(
            "join_policy IN ('open', 'request', 'invite')", name='chk_communities_join_policy'
        ),
    )

    community_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    name: Mapped[str] = mapped_column(sa.String(120))
    slug: Mapped[str] = mapped_column(sa.String(60), unique=True)
    description: Mapped[str | None] = mapped_column(sa.Text)
    visibility: Mapped[str] = mapped_column(server_default='private', default='private')
    join_policy: Mapped[str] = mapped_column(server_default='request', default='request')
    is_archived: Mapped[bool] = mapped_column(server_default=sa.false(), default=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    owner: Mapped[User] = relationship(back_populates='owned_communities')
    members: Mapped[list['CommunityMember']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    join_requests: Mapped[list['JoinRequest']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    projects: Mapped[list['Project']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    chat_messages: Mapped[list['ChatMessage']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    events: Mapped[list['Event']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    ideas: Mapped[list['Idea']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    activity_log: Mapped[list['ActivityLog']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    health_metrics: Mapped[list['HealthMetric']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )
    exports: Mapped[list['Export']] = relationship(
        back_populates='community', cascade='all, delete-orphan'
    )


class Role(Base):
    """Роль в сообществе (roles)."""

    __tablename__ = 'roles'
    __table_args__ = (sa.CheckConstraint('rank BETWEEN 1 AND 100', name='chk_roles_rank'),)

    role_id: Mapped[int] = mapped_column(sa.SmallInteger, primary_key=True)
    role_code: Mapped[str] = mapped_column(sa.String(30), unique=True)
    role_name: Mapped[str] = mapped_column(sa.String(50))
    rank: Mapped[int] = mapped_column(sa.SmallInteger)

    role_permissions: Mapped[list['RolePermission']] = relationship(
        back_populates='role', cascade='all, delete-orphan'
    )


class Permission(Base):
    """Код права доступа (permissions)."""

    __tablename__ = 'permissions'

    permission_id: Mapped[int] = mapped_column(sa.SmallInteger, primary_key=True)
    permission_code: Mapped[str] = mapped_column(sa.String(50), unique=True)
    description: Mapped[str] = mapped_column(sa.String(200))

    role_permissions: Mapped[list['RolePermission']] = relationship(
        back_populates='permission', cascade='all, delete-orphan'
    )


class RolePermission(Base):
    """Связь роль ↔ право (role_permissions)."""

    __tablename__ = 'role_permissions'

    role_id: Mapped[int] = mapped_column(
        sa.SmallInteger, sa.ForeignKey('forway.roles.role_id', ondelete='CASCADE'), primary_key=True
    )
    permission_id: Mapped[int] = mapped_column(
        sa.SmallInteger,
        sa.ForeignKey('forway.permissions.permission_id', ondelete='CASCADE'),
        primary_key=True,
    )

    role: Mapped[Role] = relationship(back_populates='role_permissions')
    permission: Mapped[Permission] = relationship(back_populates='role_permissions')


class CommunityMember(Base):
    """Членство пользователя в сообществе (community_members)."""

    __tablename__ = 'community_members'
    __table_args__ = (
        sa.CheckConstraint("status IN ('active', 'banned', 'left')", name='chk_community_members_status'),
    )

    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE'), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='CASCADE'), primary_key=True
    )
    status: Mapped[str] = mapped_column(server_default='active', default='active')
    joined_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='members')
    member_roles: Mapped[list['MemberRole']] = relationship(
        back_populates='community_member', cascade='all, delete-orphan'
    )


class MemberRole(Base):
    """Назначенная роль участника сообщества (member_roles)."""

    __tablename__ = 'member_roles'

    community_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    role_id: Mapped[int] = mapped_column(
        sa.SmallInteger, sa.ForeignKey('forway.roles.role_id')
    )
    assigned_by: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    assigned_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    __table_args__ = (
        sa.ForeignKeyConstraint(
            ['community_id', 'user_id'],
            ['forway.community_members.community_id', 'forway.community_members.user_id'],
            ondelete='CASCADE',
        ),
    )

    community_member: Mapped[CommunityMember] = relationship(back_populates='member_roles')
    role: Mapped[Role] = relationship()


class JoinRequest(Base):
    """Заявка на вступление в сообщество (join_requests)."""

    __tablename__ = 'join_requests'
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name='chk_join_requests_status'
        ),
        sa.Index(
            'ux_join_pending',
            'community_id',
            'user_id',
            unique=True,
            postgresql_where=sa.text("status = 'pending'"),
        ),
    )

    request_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='CASCADE')
    )
    message: Mapped[str | None] = mapped_column(sa.String(500))
    status: Mapped[str] = mapped_column(server_default='pending', default='pending')
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    reviewed_by: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    community: Mapped[Community] = relationship(back_populates='join_requests')


# ---------------------------------------------------------------------------
# Проекты и задачи
# ---------------------------------------------------------------------------


class Project(Base):
    """Проект сообщества (projects)."""

    __tablename__ = 'projects'
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('planned', 'active', 'on_hold', 'completed', 'archived')",
            name='chk_projects_status',
        ),
        sa.CheckConstraint(
            'due_date IS NULL OR start_date IS NULL OR due_date >= start_date',
            name='chk_projects_dates',
        ),
    )

    project_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='RESTRICT')
    )
    name: Mapped[str] = mapped_column(sa.String(150))
    description: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(server_default='active', default='active')
    start_date: Mapped[date | None] = mapped_column(sa.Date)
    due_date: Mapped[date | None] = mapped_column(sa.Date)
    created_by: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='projects')
    tasks: Mapped[list['Task']] = relationship(
        back_populates='project', cascade='all, delete-orphan'
    )


class Task(Base):
    """Задача проекта (tasks)."""

    __tablename__ = 'tasks'
    __table_args__ = (
        sa.CheckConstraint('length(trim(title)) > 0', name='chk_tasks_title'),
        sa.Index('ix_tasks_project_status', 'project_id', 'status', 'position'),
        sa.Index(
            'ix_tasks_assignee',
            'assignee_id',
            postgresql_where=sa.text("status <> 'done'"),
        ),
    )

    task_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.projects.project_id', ondelete='CASCADE')
    )
    title: Mapped[str] = mapped_column(sa.String(200))
    description: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[TaskStatus] = mapped_column(
        TaskStatusType, server_default=sa.text("'todo'"), default=TaskStatus.todo
    )
    priority: Mapped[TaskPriority] = mapped_column(
        TaskPriorityType, server_default=sa.text("'medium'"), default=TaskPriority.medium
    )
    assignee_id: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    reporter_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    due_date: Mapped[date | None] = mapped_column(sa.Date)
    position: Mapped[int] = mapped_column(sa.Integer, server_default='0', default=0)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    project: Mapped[Project] = relationship(back_populates='tasks')
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id])
    reporter: Mapped[User] = relationship(foreign_keys=[reporter_id])
    comments: Mapped[list['Comment']] = relationship(
        back_populates='task', cascade='all, delete-orphan'
    )
    status_history: Mapped[list['TaskStatusHistory']] = relationship(
        back_populates='task', cascade='all, delete-orphan'
    )


class TaskStatusHistory(Base):
    """История смены статусов задачи (task_status_history, append-only)."""

    __tablename__ = 'task_status_history'

    history_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.tasks.task_id', ondelete='CASCADE')
    )
    old_status: Mapped[TaskStatus | None] = mapped_column(TaskStatusType)
    new_status: Mapped[TaskStatus] = mapped_column(TaskStatusType)
    changed_by: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    changed_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    task: Mapped[Task] = relationship(back_populates='status_history')


class Comment(Base):
    """Комментарий к задаче (comments)."""

    __tablename__ = 'comments'
    __table_args__ = (
        sa.CheckConstraint('length(body) BETWEEN 1 AND 5000', name='chk_comments_body'),
    )

    comment_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.tasks.task_id', ondelete='CASCADE')
    )
    author_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    body: Mapped[str] = mapped_column(sa.Text)
    is_deleted: Mapped[bool] = mapped_column(server_default=sa.false(), default=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    edited_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    task: Mapped[Task] = relationship(back_populates='comments')
    author: Mapped[User] = relationship()


# ---------------------------------------------------------------------------
# Чат, события, идеи и голоса
# ---------------------------------------------------------------------------


class ChatMessage(Base):
    """Сообщение чата сообщества (chat_messages)."""

    __tablename__ = 'chat_messages'
    __table_args__ = (
        sa.CheckConstraint('length(body) BETWEEN 1 AND 4000', name='chk_chat_messages_body'),
        sa.Index(
            'ix_chat_community_time',
            'community_id',
            sa.text('created_at DESC'),
        ),
    )

    message_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    author_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    reply_to_id: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.chat_messages.message_id', ondelete='SET NULL')
    )
    body: Mapped[str] = mapped_column(sa.Text)
    is_deleted: Mapped[bool] = mapped_column(server_default=sa.false(), default=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='chat_messages')
    author: Mapped[User] = relationship()
    reply_to: Mapped['ChatMessage | None'] = relationship(remote_side=[message_id])


class Event(Base):
    """Событие сообщества (events)."""

    __tablename__ = 'events'
    __table_args__ = (sa.CheckConstraint('ends_at >= starts_at', name='chk_events_time'),)

    event_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    creator_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    title: Mapped[str] = mapped_column(sa.String(150))
    description: Mapped[str | None] = mapped_column(sa.Text)
    location: Mapped[str | None] = mapped_column(sa.String(200))
    starts_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='events')
    creator: Mapped[User] = relationship()


class Idea(Base):
    """Идея сообщества (ideas)."""

    __tablename__ = 'ideas'
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('open', 'voting', 'accepted', 'rejected')", name='chk_ideas_status'
        ),
    )

    idea_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    author_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='RESTRICT')
    )
    title: Mapped[str] = mapped_column(sa.String(150))
    description: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(server_default='voting', default='voting')
    voting_deadline: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='ideas')
    author: Mapped[User] = relationship()
    votes: Mapped[list['Vote']] = relationship(back_populates='idea', cascade='all, delete-orphan')


class Vote(Base):
    """Голос за идею (votes, один голос пользователя на идею)."""

    __tablename__ = 'votes'
    __table_args__ = (
        sa.CheckConstraint('value IN (-1, 1)', name='chk_votes_value'),
        sa.UniqueConstraint('idea_id', 'user_id', name='ux_votes_idea_user'),
    )

    vote_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    idea_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.ideas.idea_id', ondelete='CASCADE')
    )
    user_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='CASCADE')
    )
    value: Mapped[int] = mapped_column(sa.SmallInteger)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    idea: Mapped[Idea] = relationship(back_populates='votes')
    user: Mapped[User] = relationship()


# ---------------------------------------------------------------------------
# Аналитика: активность, здоровье, экспорт
# ---------------------------------------------------------------------------


class ActivityLog(Base):
    """Журнал активности (activity_log, append-only: UPDATE/DELETE отозваны)."""

    __tablename__ = 'activity_log'
    __table_args__ = (
        sa.Index('ix_activity_community_time', 'community_id', 'created_at'),
        sa.Index('ix_activity_user_time', 'user_id', 'created_at'),
    )

    activity_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    user_id: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    action_type: Mapped[str] = mapped_column(sa.String(40))
    entity_type: Mapped[str] = mapped_column(sa.String(30))
    entity_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    details: Mapped[dict | None] = mapped_column(postgresql.JSONB)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='activity_log')
    user: Mapped[User | None] = relationship()


class HealthMetric(Base):
    """Метрики здоровья сообщества за период (health_metrics)."""

    __tablename__ = 'health_metrics'
    __table_args__ = (
        sa.CheckConstraint('members_total >= 0', name='chk_health_members_total'),
        sa.CheckConstraint('health_index BETWEEN 0 AND 100', name='chk_health_index'),
        sa.UniqueConstraint('community_id', 'period_end', name='ux_health_period'),
    )

    metric_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    period_start: Mapped[date] = mapped_column(sa.Date)
    period_end: Mapped[date] = mapped_column(sa.Date)
    members_total: Mapped[int] = mapped_column(sa.Integer)
    active_share: Mapped[Decimal] = mapped_column(sa.Numeric(5, 4))
    ontime_share: Mapped[Decimal] = mapped_column(sa.Numeric(5, 4))
    engagement_share: Mapped[Decimal] = mapped_column(sa.Numeric(5, 4))
    retention_share: Mapped[Decimal] = mapped_column(sa.Numeric(5, 4))
    health_index: Mapped[Decimal] = mapped_column(sa.Numeric(5, 2))
    calculated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='health_metrics')


class Export(Base):
    """Запись об экспорте данных (exports)."""

    __tablename__ = 'exports'
    __table_args__ = (
        sa.CheckConstraint(
            "export_type IN ('tasks', 'activity', 'members', 'health')", name='chk_exports_type'
        ),
        sa.CheckConstraint("file_format IN ('csv', 'xlsx')", name='chk_exports_format'),
        sa.CheckConstraint('rows_count >= 0', name='chk_exports_rows_count'),
    )

    export_id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    community_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.communities.community_id', ondelete='CASCADE')
    )
    user_id: Mapped[int | None] = mapped_column(
        sa.BigInteger, sa.ForeignKey('forway.users.user_id', ondelete='SET NULL')
    )
    export_type: Mapped[str] = mapped_column(sa.String(20))
    file_format: Mapped[str] = mapped_column(sa.String(4))
    rows_count: Mapped[int] = mapped_column(sa.Integer)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    community: Mapped[Community] = relationship(back_populates='exports')
    user: Mapped[User | None] = relationship()
