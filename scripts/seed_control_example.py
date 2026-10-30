"""Сид контрольного примера ТЗ §4.2 (PostgreSQL, схема forway).

Детерминированный набор: 12 пользователей, 2 сообщества, 4 проекта,
26 задач, 436 строк activity_log. Цель — fn_calc_health даёт ровно
IT-клуб = 76.59 (A=8/9, T=9/18, E=8/9, R=6/7) и Волонтёрский центр = 75.00
(n=6, A=1, T=1/6, E=1, R=1) на момент после одобрения заявки Софьи
(§4.2.2 верификации; в сиде она ещё pending, поэтому ИЗ здесь не считаем —
контролируем составляющие A/T/E/R и точное число строк активности).

Триггерная ловушка: прямые INSERT в tasks/comments/chat_messages/votes/
ideas/events огнём бы триггеры и породили свои строки activity_log/
task_status_history. Поэтому вся транзакция сида выполняется с
SET session_replication_role = 'replica' (суперпользователь postgres),
а activity_log и task_status_history заполняются ВРУЧНУЮ — зеркально тому,
что писали бы триггеры (db/02_logic.sql), включая details и entity_id.

Идемпотентность: в начале — TRUNCATE ... RESTART IDENTITY CASCADE по всем
21 таблице (справочники roles/permissions/role_permissions вставляются заново).

Запуск: backend/.venv/Scripts/python.exe scripts/seed_control_example.py
"""

import random
import sys
from datetime import date, datetime, timedelta, timezone

# Корректный вывод кириллицы и символов в любой консоли Windows (cp1251)
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ('utf-8', 'utf8'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

import psycopg
from argon2.low_level import Type, hash_secret
from psycopg.types.json import Json

DB_DSN = 'dbname=forway user=postgres host=127.0.0.1 port=5432'
SEED = 20260210

TABLES_21 = [
    'users', 'user_2fa_settings', 'user_sessions',
    'communities', 'roles', 'permissions', 'role_permissions',
    'community_members', 'member_roles', 'join_requests',
    'projects', 'tasks', 'task_status_history', 'comments',
    'chat_messages', 'events', 'ideas', 'votes',
    'activity_log', 'health_metrics', 'exports',
]

ROLES = [
    (1, 'owner', 'Владелец', 100),
    (2, 'admin', 'Администратор', 80),
    (3, 'moderator', 'Модератор', 60),
    (4, 'member', 'Участник', 20),
    (5, 'analyst', 'Аналитик', 40),
]
PERMISSIONS = [
    (1, 'community.manage', 'Изменение параметров сообщества'),
    (2, 'members.manage', 'Приём заявок и исключение участников'),
    (3, 'roles.assign', 'Назначение ролей участникам'),
    (4, 'project.create', 'Создание и изменение проектов'),
    (5, 'task.create', 'Создание задач'),
    (6, 'task.update_any', 'Изменение любых задач'),
    (7, 'task.update_own', 'Изменение своих задач'),
    (8, 'task.delete', 'Удаление задач'),
    (9, 'comment.create', 'Комментирование задач'),
    (10, 'chat.write', 'Отправка сообщений в чат'),
    (11, 'chat.moderate', 'Удаление чужих сообщений чата'),
    (12, 'event.manage', 'Создание и изменение событий'),
    (13, 'idea.create', 'Предложение идей'),
    (14, 'vote.cast', 'Участие в голосованиях'),
    (15, 'analytics.view', 'Просмотр аналитического дашборда'),
    (16, 'data.export', 'Экспорт данных'),
]
ROLE_PERMISSIONS = (
    [(1, pid) for pid in range(1, 17)]
    + [(2, pid) for pid in range(2, 17)]
    + [(3, pid) for pid in (4, 5, 6, 7, 9, 10, 11, 12, 13, 14)]
    + [(4, pid) for pid in (7, 9, 10, 13, 14)]
    + [(5, pid) for pid in (15, 16)]
)

USERS = [
    ('alexey.volkov@example.com', 'Алексей Волков'),
    ('maria.kovalyova@example.com', 'Мария Ковалёва'),
    ('ivan.petrov@example.com', 'Иван Петров'),
    ('sofya.kuznetsova@example.com', 'Софья Кузнецова'),
    ('darya.orlova@example.com', 'Дарья Орлова'),
    ('kirill.sokolov@example.com', 'Кирилл Соколов'),
    ('olga.smirnova@example.com', 'Ольга Смирнова'),
    ('dmitry.morozov@example.com', 'Дмитрий Морозов'),
    ('anna.pavlova@example.com', 'Анна Павлова'),
    ('polina.zaytseva@example.com', 'Полина Зайцева'),
    ('sergey.lebedev@example.com', 'Сергей Лебедев'),
    ('ekaterina.novikova@example.com', 'Екатерина Новикова'),
]

CHAT_PHRASES = [
    'Привет всем! Как дела с задачами?',
    'Сегодня созвон в 19:00, не забудьте',
    'Запушил правки, посмотрите пожалуйста',
    'Кто-нибудь разбирался с деплоем?',
    'Отличная работа на этой неделе!',
    'Нужна помощь с тестированием',
    'Выложил новые макеты в общую папку',
    'Дедлайн переносим на пятницу',
    'Всем спасибо за вчерашнее обсуждение',
    'Подскажите, где лежит актуальная документация?',
    'Добавил пункты в чек-лист',
    'Голосуем за дату встречи?',
    'Статус по моим задачам: всё в срок',
    'Нашёл баг на странице регистрации',
    'Предлагаю обсудить на митапе',
    'Кто берёт задачу по дизайну?',
    'Обновил roadmap проекта',
    'Напоминаю про отчётность до конца недели',
    'Классная идея, поддерживаю!',
    'Давно сюда не заглядывал, что нового?',
]

rng = random.Random(SEED)
UTC = timezone.utc


def ts(day: date, hour: int = 12, minute: int = 0) -> datetime:
    """Детерминированная отметка времени (полдень UTC — дата стабильна)."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def main() -> None:
    with psycopg.connect(DB_DSN) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        today = conn.execute('SELECT current_date').fetchone()[0]

        # ---- Полная очистка (идемпотентность) ------------------------------
        conn.execute(
            'TRUNCATE TABLE {} RESTART IDENTITY CASCADE'.format(
                ', '.join(f'forway.{t}' for t in TABLES_21)
            )
        )
        print('Таблицы схемы forway очищены (TRUNCATE ... CASCADE, 21 таблица).')

        # ---- Отключаем триггеры и FK на время загрузки ----------------------
        conn.execute("SET session_replication_role = 'replica'")

        # ---- Справочники (пересоздаются после TRUNCATE) ---------------------
        with conn.cursor() as cur:
            cur.executemany(
                'INSERT INTO forway.roles (role_id, role_code, role_name, rank) VALUES (%s, %s, %s, %s)',
                ROLES,
            )
            cur.executemany(
                'INSERT INTO forway.permissions (permission_id, permission_code, description) '
                'VALUES (%s, %s, %s)',
                PERMISSIONS,
            )
            cur.executemany(
                'INSERT INTO forway.role_permissions (role_id, permission_id) VALUES (%s, %s)',
                ROLE_PERMISSIONS,
            )

        # ---- Пользователи: один общий детерминированный Argon2id-хеш ------
        password_hash = hash_secret(
            b'pass1234', b'forway-control-salt', time_cost=3, memory_cost=65536,
            parallelism=4, hash_len=32, type=Type.ID,
        ).decode()
        uid: dict[str, int] = {}
        for i, (email, name) in enumerate(USERS):
            created = ts(today + timedelta(days=-60 + round(20 * i / 11)), 9)
            row = conn.execute(
                'INSERT INTO forway.users (email, password_hash, display_name, created_at) '
                'VALUES (%s, %s, %s, %s) RETURNING user_id',
                (email, password_hash, name, created),
            ).fetchone()
            uid[email] = row[0]

        # ---- Сообщества, членство, роли, заявка Софьи ----------------------
        it_cid = conn.execute(
            'INSERT INTO forway.communities (owner_id, name, slug, description, visibility, '
            "join_policy, created_at) VALUES (%s, 'IT-клуб «Байт»', 'it-bayt', "
            "'Сообщество разработчиков и энтузиастов IT', 'public', 'request', %s) "
            'RETURNING community_id',
            (uid['alexey.volkov@example.com'], ts(today + timedelta(days=-55))),
        ).fetchone()[0]
        vol_cid = conn.execute(
            'INSERT INTO forway.communities (owner_id, name, slug, description, visibility, '
            "join_policy, created_at) VALUES (%s, 'Волонтёрский центр «Шаг навстречу»', "
            "'shag-navstrechu', 'Помощь городу и людям', 'public', 'open', %s) "
            'RETURNING community_id',
            (uid['polina.zaytseva@example.com'], ts(today + timedelta(days=-50))),
        ).fetchone()[0]

        role_id = {code: rid for rid, code, _name, _rank in ROLES}

        def add_member(cid: int, email: str, *role_codes: str, joined: date) -> None:
            conn.execute(
                'INSERT INTO forway.community_members (community_id, user_id, status, joined_at) '
                "VALUES (%s, %s, 'active', %s)",
                (cid, uid[email], ts(joined, 10)),
            )
            for code in role_codes:
                conn.execute(
                    'INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by, '
                    'assigned_at) VALUES (%s, %s, %s, %s, %s)',
                    (cid, uid[email], role_id[code], cid_owner[cid], ts(joined, 10)),
                )

        cid_owner = {it_cid: uid['alexey.volkov@example.com'], vol_cid: uid['polina.zaytseva@example.com']}

        it_day1 = today + timedelta(days=-55)
        add_member(it_cid, 'alexey.volkov@example.com', 'owner', joined=it_day1)
        add_member(it_cid, 'maria.kovalyova@example.com', 'admin', 'member', joined=it_day1 + timedelta(days=2))
        add_member(it_cid, 'ivan.petrov@example.com', 'moderator', 'member', joined=it_day1 + timedelta(days=3))
        add_member(it_cid, 'darya.orlova@example.com', 'analyst', 'member', joined=it_day1 + timedelta(days=5))
        add_member(it_cid, 'kirill.sokolov@example.com', 'member', joined=it_day1 + timedelta(days=6))
        add_member(it_cid, 'olga.smirnova@example.com', 'member', joined=it_day1 + timedelta(days=7))
        add_member(it_cid, 'dmitry.morozov@example.com', 'member', joined=it_day1 + timedelta(days=8))
        add_member(it_cid, 'anna.pavlova@example.com', 'member', joined=it_day1 + timedelta(days=9))

        vol_day1 = today + timedelta(days=-50)
        add_member(vol_cid, 'polina.zaytseva@example.com', 'owner', joined=vol_day1)
        add_member(vol_cid, 'kirill.sokolov@example.com', 'moderator', 'member', joined=vol_day1 + timedelta(days=1))
        add_member(vol_cid, 'olga.smirnova@example.com', 'member', joined=vol_day1 + timedelta(days=2))
        add_member(vol_cid, 'dmitry.morozov@example.com', 'member', joined=vol_day1 + timedelta(days=3))
        add_member(vol_cid, 'sergey.lebedev@example.com', 'member', joined=vol_day1 + timedelta(days=4))
        add_member(vol_cid, 'ekaterina.novikova@example.com', 'member', joined=vol_day1 + timedelta(days=5))

        # Софья Кузнецова — НЕ участник IT-клуба: pending-заявка (одобряется в §4.2.2)
        conn.execute(
            'INSERT INTO forway.join_requests (community_id, user_id, message, status, created_at) '
            "VALUES (%s, %s, %s, 'pending', %s)",
            (
                it_cid,
                uid['sofya.kuznetsova@example.com'],
                'Здравствуйте! Хочу участвовать в жизни клуба: бэкенд, код-ревью, митапы.',
                ts(today + timedelta(days=-3), 18),
            ),
        )

        # ---- Проекты --------------------------------------------------------
        def add_project(cid: int, name: str, created: date, created_by: int) -> int:
            return conn.execute(
                'INSERT INTO forway.projects (community_id, name, description, status, start_date, '
                'due_date, created_by, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) '
                'RETURNING project_id',
                (
                    cid, name, f'Проект «{name}»', 'active',
                    today + timedelta(days=-40), today + timedelta(days=30),
                    created_by, ts(created, 11),
                ),
            ).fetchone()[0]

        site_pid = add_project(it_cid, 'Сайт клуба', today + timedelta(days=-45), uid['alexey.volkov@example.com'])
        hack_pid = add_project(it_cid, 'Хакатон «БайтКод»', today + timedelta(days=-40), uid['alexey.volkov@example.com'])
        heat_pid = add_project(vol_cid, 'Акция «Тепло рядом»', today + timedelta(days=-35), uid['polina.zaytseva@example.com'])
        fest_pid = add_project(vol_cid, 'Фестиваль «Шаг»', today + timedelta(days=-30), uid['polina.zaytseva@example.com'])

        # ---- План активности (собирается здесь, вставляется в конце) -------
        activity: list[tuple] = []  # (community_id, user_id, type, entity_type, entity_id, details, created_at)

        def log(cid: int, user: int, action: str, entity_type: str, entity_id: int,
                details: dict | None, moment: datetime) -> None:
            activity.append((cid, user, action, entity_type, entity_id, details, moment))

        # ---- Задачи + история статусов (вручную, как триггеры) -------------
        # Сценарии: ontime=[in_progress→done], late=[todo→in_progress, in_progress→done],
        #           late1=[todo→done], wip=[todo→in_progress], new=[INSERT]
        it_assignees = [
            'maria.kovalyova@example.com', 'ivan.petrov@example.com', 'darya.orlova@example.com',
            'kirill.sokolov@example.com', 'olga.smirnova@example.com', 'dmitry.morozov@example.com',
            'anna.pavlova@example.com',
        ]

        def add_task(cid: int, pid: int, title: str, reporter: int, assignee: int | None,
                     scenario: str, created: date, due: date | None, position: int,
                     completed: date | None) -> int:
            status = 'done' if scenario in ('ontime', 'late', 'late1') else (
                'in_progress' if scenario == 'wip' else 'todo')
            tid = conn.execute(
                'INSERT INTO forway.tasks (project_id, title, status, priority, assignee_id, '
                'reporter_id, due_date, position, created_at, updated_at, completed_at) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING task_id',
                (
                    pid, title, status, rng.choice(['low', 'medium', 'high']), assignee,
                    reporter, due, position, ts(created, 9), ts(created, 9),
                    ts(completed, 16) if completed else None,
                ),
            ).fetchone()[0]
            log(cid, reporter, 'task_created', 'tasks', tid, {'title': title}, ts(created, 9))
            # INSERT-запись истории (эмуляция trg_tasks_status_history при INSERT)
            conn.execute(
                'INSERT INTO forway.task_status_history (task_id, old_status, new_status, '
                'changed_by, changed_at) VALUES (%s, NULL, %s, %s, %s)',
                (tid, 'todo', reporter, ts(created, 9)),
            )
            transitions = {
                'ontime': [('todo', 'done', 4)],
                'late': [('todo', 'in_progress', 2), ('in_progress', 'done', 5)],
                'late1': [('todo', 'done', 3)],
                'wip': [('todo', 'in_progress', 3)],
                'new': [],
            }[scenario]
            # Смены статусов «делает» исполнитель (как fn_current_user_id() в триггере),
            # поэтому активность task_status_changed идёт от assignee, а не от reporter —
            # иначе «отвалившийся» владелец Алексей получил бы активность в текущем периоде.
            mover = assignee if assignee is not None else reporter
            for old, new, hour in transitions:
                moment = ts(min(completed or created, today), hour)
                conn.execute(
                    'INSERT INTO forway.task_status_history (task_id, old_status, new_status, '
                    'changed_by, changed_at) VALUES (%s, %s, %s, %s, %s)',
                    (tid, old, new, mover, moment),
                )
                log(cid, mover, 'task_status_changed', 'tasks', tid,
                    {'from': old, 'to': new}, moment)
            return tid

        task_ids: list[int] = []
        # IT «Сайт клуба»: 5 в срок, 4 с опозданием (3 задачи репортит Алексей в prev-окне)
        for i in range(9):
            ontime = i < 5
            reporter = uid['alexey.volkov@example.com'] if i < 3 else uid['ivan.petrov@example.com']
            created = (today + timedelta(days=-45 + i * 2)) if i < 3 else (today + timedelta(days=-25 + i))
            due = today + timedelta(days=-28 + i * 3) if ontime else today + timedelta(days=-25 + i * 2)
            completed = due if ontime else due + timedelta(days=1 + i % 3)
            task_ids.append(add_task(
                it_cid, site_pid, f'Задача сайта №{i + 1}', reporter,
                uid[it_assignees[i % len(it_assignees)]],
                'ontime' if ontime else 'late', created, due, i, completed,
            ))
        # IT «Хакатон»: 4 в срок, 5 с опозданием (репортер Иван)
        for i in range(9):
            ontime = i < 4
            due = today + timedelta(days=-27 + i * 3) if ontime else today + timedelta(days=-24 + i * 2)
            completed = due if ontime else due + timedelta(days=1 + (i + 1) % 3)
            task_ids.append(add_task(
                it_cid, hack_pid, f'Задача хакатона №{i + 1}', uid['ivan.petrov@example.com'],
                uid[it_assignees[(i + 2) % len(it_assignees)]],
                'ontime' if ontime else 'late', today + timedelta(days=-20 + i), due, i, completed,
            ))
        # Волонтёрский «Тепло рядом»: 1 в срок + 2 с опозданием (репортер Полина)
        for i in range(3):
            ontime = i == 0
            due = today + timedelta(days=-10 if ontime else -22 + i * 4)
            completed = due if ontime else due + timedelta(days=1 + i % 2)
            task_ids.append(add_task(
                vol_cid, heat_pid, f'Задача акции №{i + 1}', uid['polina.zaytseva@example.com'],
                uid[['kirill.sokolov@example.com', 'olga.smirnova@example.com', 'dmitry.morozov@example.com'][i]],
                'ontime' if ontime else 'late1', today + timedelta(days=-26 + i * 3), due, i, completed,
            ))
        # Волонтёрский «Фестиваль»: 3 с опозданием + todo + in_progress (репортер Кирилл)
        for i in range(3):
            due = today + timedelta(days=-21 + i * 4)
            task_ids.append(add_task(
                vol_cid, fest_pid, f'Задача фестиваля №{i + 1}', uid['kirill.sokolov@example.com'],
                uid[['sergey.lebedev@example.com', 'ekaterina.novikova@example.com', 'olga.smirnova@example.com'][i]],
                'late1', today + timedelta(days=-18 + i * 3), due, i, due + timedelta(days=2),
            ))
        task_ids.append(add_task(
            vol_cid, fest_pid, 'Задача фестиваля №4', uid['polina.zaytseva@example.com'],
            uid['dmitry.morozov@example.com'], 'wip', today + timedelta(days=-9), None, 0, None,
        ))
        task_ids.append(add_task(
            vol_cid, fest_pid, 'Задача фестиваля №5', uid['kirill.sokolov@example.com'],
            uid['ekaterina.novikova@example.com'], 'new', today + timedelta(days=-6), None, 0, None,
        ))

        # ---- Идеи и голоса --------------------------------------------------
        idea_ids: dict[str, int] = {}

        def add_idea(cid: int, author: int, title: str, status: str, created: date,
                     deadline: date | None = None) -> int:
            iid = conn.execute(
                'INSERT INTO forway.ideas (community_id, author_id, title, description, status, '
                'voting_deadline, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING idea_id',
                (cid, author, title, f'Описание идеи «{title}»', status,
                 ts(deadline, 20) if deadline else None, ts(created, 14)),
            ).fetchone()[0]
            log(cid, author, 'idea_created', 'ideas', iid, None, ts(created, 14))
            return iid

        meetup_iid = add_idea(it_cid, uid['ivan.petrov@example.com'],
                              'Еженедельные митапы по пятницам', 'voting',
                              today + timedelta(days=-7), today + timedelta(days=14))
        idea_ids['meetup'] = meetup_iid
        lab_iid = add_idea(it_cid, uid['maria.kovalyova@example.com'],
                           'Лаборатория открытых проектов', 'accepted', today + timedelta(days=-15))
        old_iid = add_idea(it_cid, uid['sofya.kuznetsova@example.com'],
                           'Архив старых проектов клуба', 'rejected', today + timedelta(days=-20))
        vol_idea1 = add_idea(vol_cid, uid['polina.zaytseva@example.com'],
                             'Сбор тёплых вещей на зиму', 'voting',
                             today + timedelta(days=-10), today + timedelta(days=10))
        vol_idea2 = add_idea(vol_cid, uid['kirill.sokolov@example.com'],
                             'Волонтёрский лагерь выходного дня', 'voting',
                             today + timedelta(days=-5), today + timedelta(days=7))

        def add_vote(cid: int, iid: int, user: int, value: int, moment: date) -> None:
            conn.execute(
                'INSERT INTO forway.votes (idea_id, user_id, value, created_at) VALUES (%s, %s, %s, %s)',
                (iid, user, value, ts(moment, 15)),
            )
            log(cid, user, 'vote_cast', 'votes', iid, None, ts(moment, 15))

        # «Митапы» — 0 голосов в сиде (голосование в §4.2.4); голоса по остальным идеям:
        for iid, votes, cid in (
            (lab_iid, [('maria.kovalyova@example.com', 1, -12),
                       ('darya.orlova@example.com', 1, -11),
                       ('kirill.sokolov@example.com', -1, -10)], it_cid),
            (old_iid, [('olga.smirnova@example.com', 1, -13),
                       ('anna.pavlova@example.com', -1, -12)], it_cid),
            (vol_idea1, [('polina.zaytseva@example.com', 1, -8),
                         ('sergey.lebedev@example.com', 1, -6),
                         ('kirill.sokolov@example.com', 1, -3)], vol_cid),
            (vol_idea2, [('olga.smirnova@example.com', -1, -9),
                         ('ekaterina.novikova@example.com', 1, -2),
                         ('dmitry.morozov@example.com', -1, -11)], vol_cid),
        ):
            for user_email, value, day in votes:
                add_vote(cid, iid, uid[user_email], value, today + timedelta(days=day))

        # ---- События --------------------------------------------------------
        def add_event(cid: int, creator: int, title: str, starts: date, ends: date) -> None:
            eid = conn.execute(
                'INSERT INTO forway.events (community_id, creator_id, title, description, location, '
                'starts_at, ends_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) '
                'RETURNING event_id',
                (cid, creator, title, f'Событие «{title}»', 'Онлайн / офис клуба',
                 ts(starts, 17), ts(ends, 20), ts(starts + timedelta(days=-2), 12)),
            ).fetchone()[0]
            log(cid, creator, 'event_created', 'events', eid, None, ts(starts + timedelta(days=-2), 12))

        add_event(it_cid, uid['maria.kovalyova@example.com'], 'Митап: современный бэкенд',
                  today + timedelta(days=7), today + timedelta(days=7))
        add_event(it_cid, uid['maria.kovalyova@example.com'], 'Воркшоп по алгоритмам',
                  today + timedelta(days=14), today + timedelta(days=14))
        add_event(it_cid, uid['ivan.petrov@example.com'], 'Демо-день проектов клуба',
                  today + timedelta(days=-21), today + timedelta(days=-21))
        add_event(vol_cid, uid['polina.zaytseva@example.com'], 'Субботник в парке',
                  today + timedelta(days=10), today + timedelta(days=10))
        add_event(vol_cid, uid['polina.zaytseva@example.com'], 'Сбор гуманитарной помощи',
                  today + timedelta(days=3), today + timedelta(days=3))
        add_event(vol_cid, uid['kirill.sokolov@example.com'], 'Встреча координаторов',
                  today + timedelta(days=-35), today + timedelta(days=-35))

        # ---- Комментарии к задачам (ровно 6 → comment_added ×6) ------------
        def add_comment(cid: int, tid: int, author: int, body: str, moment: date) -> None:
            conn.execute(
                'INSERT INTO forway.comments (task_id, author_id, body, created_at) '
                'VALUES (%s, %s, %s, %s)',
                (tid, author, body, ts(moment, 13)),
            )
            log(cid, author, 'comment_added', 'comments', tid, None, ts(moment, 13))

        site_done = task_ids[0]  # первая задача сайта (done)
        hack_done = task_ids[10]
        add_comment(it_cid, site_done, uid['maria.kovalyova@example.com'],
                    'Проверила на staging — работает как часы.', today + timedelta(days=-5))
        add_comment(it_cid, hack_done, uid['ivan.petrov@example.com'],
                    'Жюри подтвердило состав критериев.', today + timedelta(days=-3))
        add_comment(it_cid, task_ids[3], uid['anna.pavlova@example.com'],
                    'Возьму ревью этого блока на себя.', today + timedelta(days=-4))
        add_comment(vol_cid, task_ids[18], uid['polina.zaytseva@example.com'],
                    'Отчёт по акции сдан, всё по плану.', today + timedelta(days=-5))
        add_comment(vol_cid, task_ids[20], uid['dmitry.morozov@example.com'],
                    'Согласовал площадку с администрацией.', today + timedelta(days=-7))
        add_comment(vol_cid, task_ids[21], uid['ekaterina.novikova@example.com'],
                    'Афиша отправлена в печать.', today + timedelta(days=-8))

        # ---- Чат: обязательные сообщения по сюжету, затем наполнитель ------
        chat_plan: list[tuple[int, int, date]] = []  # (community_id, user_id, day)

        def chat(cid: int, email: str, day: date) -> None:
            chat_plan.append((cid, uid[email], day))

        # prev-окно [today-59, today-30]: ровно 7 пользователей IT (Алексей — 3 task_created
        # уже учтены; здесь его НЕТ) + по одному у Марии, Ивана, Софьи, Дари, Кирилла, Ольги
        chat(it_cid, 'maria.kovalyova@example.com', today + timedelta(days=-35))
        chat(it_cid, 'ivan.petrov@example.com', today + timedelta(days=-40))
        chat(it_cid, 'sofya.kuznetsova@example.com', today + timedelta(days=-33))
        chat(it_cid, 'darya.orlova@example.com', today + timedelta(days=-36))
        chat(it_cid, 'kirill.sokolov@example.com', today + timedelta(days=-34))  # только IT!
        chat(it_cid, 'olga.smirnova@example.com', today + timedelta(days=-37))   # только IT!
        # Алексей Волков — только task_created в prev-окне (3 задачи сайта)
        # Дмитрий Морозов и Анна Павлова — БЕЗ активности в prev-окне

        # prev-окно волонтёрского: ровно Полина, Кирилл, Сергей
        chat(vol_cid, 'polina.zaytseva@example.com', today + timedelta(days=-40))
        chat(vol_cid, 'kirill.sokolov@example.com', today + timedelta(days=-38))   # только вол!
        chat(vol_cid, 'sergey.lebedev@example.com', today + timedelta(days=-44))
        # Ольга/Дмитрий/Екатерина — без активности волонтёрского в prev-окне

        # текущий период: engagement-минимумы (каждый из 8 IT и 6 волонтёров)
        chat(it_cid, 'sofya.kuznetsova@example.com', today + timedelta(days=-4))   # engagement Софьи
        chat(it_cid, 'darya.orlova@example.com', today + timedelta(days=-2))
        chat(it_cid, 'kirill.sokolov@example.com', today + timedelta(days=-6))
        chat(it_cid, 'olga.smirnova@example.com', today + timedelta(days=-8))
        chat(it_cid, 'dmitry.morozov@example.com', today + timedelta(days=-9))
        chat(it_cid, 'anna.pavlova@example.com', today + timedelta(days=-4))
        chat(it_cid, 'maria.kovalyova@example.com', today + timedelta(days=-6))
        chat(it_cid, 'ivan.petrov@example.com', today + timedelta(days=-1))
        chat(vol_cid, 'polina.zaytseva@example.com', today + timedelta(days=-3))
        chat(vol_cid, 'kirill.sokolov@example.com', today + timedelta(days=-1))
        chat(vol_cid, 'olga.smirnova@example.com', today + timedelta(days=-5))
        chat(vol_cid, 'dmitry.morozov@example.com', today + timedelta(days=-4))
        chat(vol_cid, 'sergey.lebedev@example.com', today + timedelta(days=-6))
        chat(vol_cid, 'ekaterina.novikova@example.com', today + timedelta(days=-2))

        # наполнитель: IT 236, волонтёрский 112 сообщений итого
        it_authors = [
            'maria.kovalyova@example.com', 'ivan.petrov@example.com', 'sofya.kuznetsova@example.com',
            'darya.orlova@example.com', 'kirill.sokolov@example.com', 'olga.smirnova@example.com',
            'dmitry.morozov@example.com', 'anna.pavlova@example.com',
        ]
        vol_authors = [
            'polina.zaytseva@example.com', 'kirill.sokolov@example.com', 'olga.smirnova@example.com',
            'dmitry.morozov@example.com', 'sergey.lebedev@example.com', 'ekaterina.novikova@example.com',
        ]
        quota = {it_cid: (236, it_authors), vol_cid: (112, vol_authors)}
        for cid, (target, authors) in quota.items():
            while sum(1 for c, _u, _d in chat_plan if c == cid) < target:
                author = rng.choice(authors)
                # 40% сообщений в окне 14 дней [today-13, today], 60% в [today-29, today-14]
                day = today + timedelta(
                    days=rng.randint(-13, 0) if rng.random() < 0.4 else rng.randint(-29, -14)
                )
                chat(cid, author, day)

        # вставка чата и его активности
        for cid, user, day in chat_plan:
            body = f'{rng.choice(CHAT_PHRASES)} (№{rng.randint(1, 999)})'
            mid = conn.execute(
                'INSERT INTO forway.chat_messages (community_id, author_id, body, created_at) '
                'VALUES (%s, %s, %s, %s) RETURNING message_id',
                (cid, user, body, ts(day, rng.randint(8, 21))),
            ).fetchone()[0]
            log(cid, user, 'chat_message', 'chat_messages', mid, None, ts(day, rng.randint(8, 21)))

        # ---- activity_log вручную (детерминированный порядок) --------------
        activity.sort(key=lambda a: (a[6], a[1], a[2], a[4]))
        rows = [
            (cid, user, action, entity_type, entity_id,
             Json(details) if isinstance(details, dict) else details, moment)
            for cid, user, action, entity_type, entity_id, details, moment in activity
        ]
        with conn.cursor() as cur:
            cur.executemany(
                'INSERT INTO forway.activity_log (community_id, user_id, action_type, entity_type, '
                'entity_id, details, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)',
                rows,
            )

        # ---- Включаем триггеры обратно и фиксируем --------------------------
        conn.execute("SET session_replication_role = 'origin'")
        conn.commit()

        # ---- Пост-контроль --------------------------------------------------
        total = conn.execute('SELECT count(*) FROM forway.activity_log').fetchone()[0]
        by_type = conn.execute(
            'SELECT action_type, count(*) FROM forway.activity_log GROUP BY action_type ORDER BY 1'
        ).fetchall()
        if total != 436:
            raise SystemExit(f'ПРОВАЛ сида: activity_log = {total}, ожидалось 436')

        # Прогноз составляющих ИЗ «после одобрения Софьи» (n_IT = 9)
        def component(cid: int, n: int, p_start: date, p_end: date) -> dict:
            a = conn.execute(
                'SELECT count(DISTINCT a.user_id) FROM forway.activity_log a '
                'JOIN forway.community_members cm USING (community_id, user_id) '
                'WHERE a.community_id = %s AND cm.status = %s '
                'AND a.created_at::date BETWEEN %s AND %s',
                (cid, 'active', p_end + timedelta(days=-13), p_end),
            ).fetchone()[0]
            # для прогноза IT добавляем Софью (станет active после §4.2.2)
            t = conn.execute(
                'SELECT count(*) FILTER (WHERE tk.completed_at::date <= tk.due_date), count(*) '
                'FROM forway.tasks tk JOIN forway.projects p USING (project_id) '
                'WHERE p.community_id = %s AND tk.due_date BETWEEN %s AND %s',
                (cid, p_start, p_end),
            ).fetchone()
            e = conn.execute(
                'SELECT count(DISTINCT a.user_id) FROM forway.activity_log a '
                'JOIN forway.community_members cm USING (community_id, user_id) '
                'WHERE a.community_id = %s AND cm.status = %s '
                "AND a.action_type IN ('comment_added','chat_message','vote_cast','idea_created') "
                'AND a.created_at::date BETWEEN %s AND %s',
                (cid, 'active', p_start, p_end),
            ).fetchone()[0]
            prev_users = conn.execute(
                'SELECT count(DISTINCT user_id) FROM forway.activity_log '
                'WHERE community_id = %s AND created_at::date BETWEEN %s AND %s',
                (cid, p_start + timedelta(days=-30), p_start + timedelta(days=-1)),
            ).fetchone()[0]
            r = conn.execute(
                'SELECT count(DISTINCT cur.user_id) FROM forway.activity_log cur '
                'WHERE cur.community_id = %s AND cur.created_at::date BETWEEN %s AND %s '
                'AND EXISTS (SELECT 1 FROM forway.activity_log pr WHERE pr.community_id = %s '
                'AND pr.user_id = cur.user_id AND pr.created_at::date BETWEEN %s AND %s)',
                (cid, p_start, p_end, cid,
                 p_start + timedelta(days=-30), p_start + timedelta(days=-1)),
            ).fetchone()[0]
            return {'A': a, 'T': t, 'E': e, 'R': (r, prev_users)}

        p_start = today + timedelta(days=-29)
        it_c = component(it_cid, 9, p_start, today)
        vol_c = component(vol_cid, 6, p_start, today)
        # Софья не member на момент сида: A/E посчитаны без неё; добавляем вручную
        it_a_users = conn.execute(
            'SELECT count(DISTINCT user_id) FROM forway.activity_log '
            'WHERE community_id = %s AND created_at::date BETWEEN %s AND %s AND user_id <> %s',
            (it_cid, today + timedelta(days=-13), today, uid['alexey.volkov@example.com']),
        ).fetchone()[0]
        it_e_users = conn.execute(
            "SELECT count(DISTINCT user_id) FROM forway.activity_log "
            'WHERE community_id = %s AND created_at::date BETWEEN %s AND %s AND user_id <> %s '
            "AND action_type IN ('comment_added','chat_message','vote_cast','idea_created')",
            (it_cid, p_start, today, uid['alexey.volkov@example.com']),
        ).fetchone()[0]

        print()
        print('=== Сводка контрольного набора ===')
        print(f'Пользователей:      {conn.execute("SELECT count(*) FROM forway.users").fetchone()[0]}')
        print(f'Сообществ:          {conn.execute("SELECT count(*) FROM forway.communities").fetchone()[0]}')
        print(f'Проектов:           {conn.execute("SELECT count(*) FROM forway.projects").fetchone()[0]}')
        print(f'Задач:              {conn.execute("SELECT count(*) FROM forway.tasks").fetchone()[0]}')
        print(f'Истории статусов:   {conn.execute("SELECT count(*) FROM forway.task_status_history").fetchone()[0]}')
        print(f'Активность (всего): {total}')
        for action, cnt in by_type:
            print(f'  {action:<22} {cnt}')
        # Прогноз ИЗ «после одобрения Софьи»: считаем честно по формуле fn_calc_health
        def forecast(a_users: int, n: int, t_pair: tuple, e_users: int, r_pair: tuple) -> float:
            t_ontime, t_total = t_pair
            t = (t_ontime / t_total) if t_total else 1.0
            r_up, r_down = r_pair
            r = (r_up / r_down) if r_down else 1.0
            return round(100 * (0.30 * a_users / n + 0.30 * t + 0.20 * e_users / n + 0.20 * r), 2)

        iz_it = forecast(it_a_users, 9, it_c['T'], it_e_users, it_c['R'])
        iz_vol = forecast(vol_c['A'], 6, vol_c['T'], vol_c['E'], vol_c['R'])
        print()
        print('Прогноз ИЗ после одобрения заявки Софьи (n_IT = 9, n_ВЦ = 6):')
        print(f'  IT-клуб:        A={it_a_users}/9, T={it_c["T"][0]}/{it_c["T"][1]}, '
              f'E={it_e_users}/9, R={it_c["R"][0]}/{it_c["R"][1]}  → ИЗ {iz_it} (ожидание 76.59)')
        print(f'  Волонтёрский:   A={vol_c["A"]}/6, T={vol_c["T"][0]}/{vol_c["T"][1]}, '
              f'E={vol_c["E"]}/6, R={vol_c["R"][0]}/{vol_c["R"][1]}  → ИЗ {iz_vol} (ожидание 75.00)')
        if iz_it != 76.59 or iz_vol != 75.00:
            print('ВНИМАНИЕ: прогноз ИЗ не совпал с контрольными значениями!')
        print()
        print('Сид контрольного примера завершён успешно.')


if __name__ == '__main__':
    try:
        main()
    except psycopg.Error as exc:
        print(f'Ошибка базы данных: {exc}', file=sys.stderr)
        sys.exit(1)
