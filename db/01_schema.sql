-- ForWay: структура базы данных (PostgreSQL 16)
CREATE SCHEMA forway;
SET search_path = forway;

CREATE TYPE task_status AS ENUM ('todo', 'in_progress', 'review', 'done');
CREATE TYPE task_priority AS ENUM ('low', 'medium', 'high', 'critical');

CREATE TABLE users (
    user_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         varchar(254) NOT NULL,
    password_hash varchar(255) NOT NULL,
    display_name  varchar(100) NOT NULL,
    avatar_url    varchar(500),
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_login_at timestamptz,
    CONSTRAINT chk_users_email CHECK (email ~* '^[^\@\s]+@[^\@\s]+\.[^\@\s]+$')
);
CREATE UNIQUE INDEX ux_users_email ON users (lower(email));

CREATE TABLE user_2fa_settings (
    user_id           bigint PRIMARY KEY REFERENCES users ON DELETE CASCADE,
    totp_secret_enc   bytea NOT NULL,
    is_enabled        boolean NOT NULL DEFAULT false,
    backup_codes_hash text[],
    enabled_at        timestamptz
);

CREATE TABLE user_sessions (
    session_id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id            bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    refresh_token_hash char(64) NOT NULL UNIQUE,
    ip_address         inet,
    user_agent         varchar(300),
    created_at         timestamptz NOT NULL DEFAULT now(),
    expires_at         timestamptz NOT NULL,
    revoked_at         timestamptz,
    CONSTRAINT chk_sessions_expires CHECK (expires_at > created_at)
);

CREATE TABLE communities (
    community_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id     bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    name         varchar(120) NOT NULL,
    slug         varchar(60) NOT NULL UNIQUE,
    description  text,
    visibility   varchar(10) NOT NULL DEFAULT 'private' CHECK (visibility IN ('public', 'private')),
    join_policy  varchar(10) NOT NULL DEFAULT 'request' CHECK (join_policy IN ('open', 'request', 'invite')),
    is_archived  boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE roles (
    role_id   smallint PRIMARY KEY,
    role_code varchar(30) NOT NULL UNIQUE,
    role_name varchar(50) NOT NULL,
    rank      smallint NOT NULL CHECK (rank BETWEEN 1 AND 100)
);

CREATE TABLE permissions (
    permission_id   smallint PRIMARY KEY,
    permission_code varchar(50) NOT NULL UNIQUE,
    description     varchar(200) NOT NULL
);

CREATE TABLE role_permissions (
    role_id       smallint REFERENCES roles ON DELETE CASCADE,
    permission_id smallint REFERENCES permissions ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE community_members (
    community_id bigint REFERENCES communities ON DELETE CASCADE,
    user_id      bigint REFERENCES users ON DELETE CASCADE,
    status       varchar(10) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'banned', 'left')),
    joined_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (community_id, user_id)
);

CREATE TABLE member_roles (
    community_id bigint,
    user_id      bigint,
    role_id      smallint NOT NULL REFERENCES roles,
    assigned_by  bigint REFERENCES users ON DELETE SET NULL,
    assigned_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (community_id, user_id, role_id),
    FOREIGN KEY (community_id, user_id) REFERENCES community_members ON DELETE CASCADE
);

CREATE TABLE join_requests (
    request_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    user_id      bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    message      varchar(500),
    status       varchar(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    reviewed_by  bigint REFERENCES users ON DELETE SET NULL,
    reviewed_at  timestamptz
);
CREATE UNIQUE INDEX ux_join_pending ON join_requests (community_id, user_id) WHERE status = 'pending';

CREATE TABLE projects (
    project_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE RESTRICT,
    name         varchar(150) NOT NULL,
    description  text,
    status       varchar(12) NOT NULL DEFAULT 'active' CHECK (status IN ('planned', 'active', 'on_hold', 'completed', 'archived')),
    start_date   date,
    due_date     date,
    created_by   bigint REFERENCES users ON DELETE SET NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_projects_dates CHECK (due_date IS NULL OR start_date IS NULL OR due_date >= start_date)
);

CREATE TABLE tasks (
    task_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id   bigint NOT NULL REFERENCES projects ON DELETE CASCADE,
    title        varchar(200) NOT NULL CHECK (length(trim(title)) > 0),
    description  text,
    status       task_status NOT NULL DEFAULT 'todo',
    priority     task_priority NOT NULL DEFAULT 'medium',
    assignee_id  bigint REFERENCES users ON DELETE SET NULL,
    reporter_id  bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    due_date     date,
    position     integer NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
);
CREATE INDEX ix_tasks_project_status ON tasks (project_id, status, position);
CREATE INDEX ix_tasks_assignee ON tasks (assignee_id) WHERE status <> 'done';

CREATE TABLE task_status_history (
    history_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    bigint NOT NULL REFERENCES tasks ON DELETE CASCADE,
    old_status task_status,
    new_status task_status NOT NULL,
    changed_by bigint REFERENCES users ON DELETE SET NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE comments (
    comment_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    bigint NOT NULL REFERENCES tasks ON DELETE CASCADE,
    author_id  bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    body       text NOT NULL CHECK (length(body) BETWEEN 1 AND 5000),
    is_deleted boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    edited_at  timestamptz
);

CREATE TABLE chat_messages (
    message_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    author_id    bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    reply_to_id  bigint REFERENCES chat_messages ON DELETE SET NULL,
    body         text NOT NULL CHECK (length(body) BETWEEN 1 AND 4000),
    is_deleted   boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_chat_community_time ON chat_messages (community_id, created_at DESC);

CREATE TABLE events (
    event_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    creator_id   bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    title        varchar(150) NOT NULL,
    description  text,
    location     varchar(200),
    starts_at    timestamptz NOT NULL,
    ends_at      timestamptz NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chk_events_time CHECK (ends_at >= starts_at)
);

CREATE TABLE ideas (
    idea_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id    bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    author_id       bigint NOT NULL REFERENCES users ON DELETE RESTRICT,
    title           varchar(150) NOT NULL,
    description     text,
    status          varchar(10) NOT NULL DEFAULT 'voting' CHECK (status IN ('open', 'voting', 'accepted', 'rejected')),
    voting_deadline timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE votes (
    vote_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    idea_id    bigint NOT NULL REFERENCES ideas ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    value      smallint NOT NULL CHECK (value IN (-1, 1)),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ux_votes_idea_user UNIQUE (idea_id, user_id)
);

CREATE TABLE activity_log (
    activity_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    user_id      bigint REFERENCES users ON DELETE SET NULL,
    action_type  varchar(40) NOT NULL,
    entity_type  varchar(30) NOT NULL,
    entity_id    bigint,
    details      jsonb,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_activity_community_time ON activity_log (community_id, created_at);
CREATE INDEX ix_activity_user_time ON activity_log (user_id, created_at);

CREATE TABLE health_metrics (
    metric_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id     bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    period_start     date NOT NULL,
    period_end       date NOT NULL,
    members_total    integer NOT NULL CHECK (members_total >= 0),
    active_share     numeric(5,4) NOT NULL,
    ontime_share     numeric(5,4) NOT NULL,
    engagement_share numeric(5,4) NOT NULL,
    retention_share  numeric(5,4) NOT NULL,
    health_index     numeric(5,2) NOT NULL CHECK (health_index BETWEEN 0 AND 100),
    calculated_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ux_health_period UNIQUE (community_id, period_end)
);

CREATE TABLE exports (
    export_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id bigint NOT NULL REFERENCES communities ON DELETE CASCADE,
    user_id      bigint REFERENCES users ON DELETE SET NULL,
    export_type  varchar(20) NOT NULL CHECK (export_type IN ('tasks', 'activity', 'members', 'health')),
    file_format  varchar(4) NOT NULL CHECK (file_format IN ('csv', 'xlsx')),
    rows_count   integer NOT NULL CHECK (rows_count >= 0),
    created_at   timestamptz NOT NULL DEFAULT now()
);
