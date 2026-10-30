"""Верификация контрольного примера ТЗ §4.2 (шаги §4.2.1–§4.2.7).

Подключение — postgres (суперпользователь, trust), кроме §4.2.5: там проверяется
RLS от роли forway_app. Шаги §4.2.3/§4.2.4 идут ЧЕРЕЗ ТРИГГЕРЫ (обычная сессия,
SET app.user_id, search_path = forway) — как реальный пользователь. Каждый шаг
печатает «§4.2.N … OK/ПРОВАЛ» с деталями; любой провал → exit 1.

Последним шагом оба индекса здоровья пересчитываются заново (после мутаций
§4.2.3–§4.2.4, которые не должны их менять) и сравниваются с 76.59 и 75.00.

Запуск: backend/.venv/Scripts/python.exe scripts/verify_control_example.py
(перед верификацией базу должен заполнить scripts/seed_control_example.py)
"""

import csv
import os
import sys
import tempfile
from datetime import datetime, timezone

# Корректный вывод кириллицы и символов в любой консоли Windows (cp1251)
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ('utf-8', 'utf8'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
from decimal import Decimal

import psycopg
from argon2.low_level import Type, hash_secret
from psycopg.errors import CheckViolation, InsufficientPrivilege, UniqueViolation

DB_DSN = 'dbname=forway user=postgres host=127.0.0.1 port=5432'
APP_DSN = 'dbname=forway user=forway_app password=app_Pa55-change-me host=127.0.0.1 port=5432'

VERIFY_START = datetime.now(timezone.utc)  # граница «сид» vs «мутации верификации»

PASSWORD_HASH = hash_secret(
    b'pass1234', b'forway-control-salt', time_cost=3, memory_cost=65536,
    parallelism=4, hash_len=32, type=Type.ID,
).decode()

failures: list[str] = []


def report(step: str, ok: bool, details: str = '') -> None:
    status = 'OK' if ok else 'ПРОВАЛ'
    print(f'§{step} … {status}' + (f' — {details}' if details else ''))
    if not ok:
        failures.append(step)


def user_id(conn, email: str) -> int:
    return conn.execute(
        'SELECT user_id FROM forway.users WHERE email = %s', (email,)
    ).fetchone()[0]


def community_id(conn, slug: str) -> int:
    return conn.execute(
        'SELECT community_id FROM forway.communities WHERE slug = %s', (slug,)
    ).fetchone()[0]


# ---------------------------------------------------------------------------
# §4.2.1 (ФТ-01) — регистрация: уникальность email, CHECK формата email
# ---------------------------------------------------------------------------

def step_421(conn) -> None:
    ok_flags: dict[str, bool] = {}
    # INSERT Виктории Ивановой → успех, id присвоен
    with conn.transaction():
        row = conn.execute(
            'INSERT INTO forway.users (email, password_hash, display_name) '
            "VALUES ('v.ivanova@example.com', %s, 'Виктория Иванова') RETURNING user_id",
            (PASSWORD_HASH,),
        ).fetchone()
        ok_flags['insert'] = row is not None and row[0] > 0
        victoria_id = row[0] if row else -1

    # Повторный INSERT в другом регистре → unique (ux_users_email)
    try:
        with conn.transaction():
            conn.execute(
                'INSERT INTO forway.users (email, password_hash, display_name) '
                "VALUES ('V.IVANOVA@EXAMPLE.COM', %s, 'Виктория Иванова')",
                (PASSWORD_HASH,),
            )
        ok_flags['unique'] = False
    except UniqueViolation:
        ok_flags['unique'] = True

    # INSERT с некорректным email → CHECK (chk_users_email)
    try:
        with conn.transaction():
            conn.execute(
                'INSERT INTO forway.users (email, password_hash, display_name) '
                "VALUES ('ivanova-forway', %s, 'Виктория Иванова')",
                (PASSWORD_HASH,),
            )
        ok_flags['check'] = False
    except CheckViolation:
        ok_flags['check'] = True

    with conn.transaction():
        conn.execute('DELETE FROM forway.users WHERE user_id = %s', (victoria_id,))
        remaining = conn.execute('SELECT count(*) FROM forway.users').fetchone()[0]
    ok_flags['cleanup'] = remaining == 12

    details = (f"insert id={ok_flags['insert']}, unique={ok_flags['unique']}, "
               f"check={ok_flags['check']}, пользователей после очистки={remaining}")
    report('4.2.1 (ФТ-01)', all(ok_flags.values()), details)


# ---------------------------------------------------------------------------
# §4.2.2 (ФТ-05/06/19) — матрица прав и одобрение заявки Софьи
# ---------------------------------------------------------------------------

def step_422(conn) -> None:
    it = community_id(conn, 'it-bayt')
    sofya = user_id(conn, 'sofya.kuznetsova@example.com')
    maria = user_id(conn, 'maria.kovalyova@example.com')
    ivan = user_id(conn, 'ivan.petrov@example.com')
    darya = user_id(conn, 'darya.orlova@example.com')

    has = lambda uid, code: conn.execute(
        'SELECT forway.fn_has_permission(%s, %s, %s)', (uid, it, code)
    ).fetchone()[0]
    checks = {
        'Мария members.manage': has(maria, 'members.manage') is True,
        'Софья members.manage': has(sofya, 'members.manage') is False,
    }

    # Одобрение заявки Софьи (idempotent: повторный прогон не ломается)
    request = conn.execute(
        "SELECT request_id FROM forway.join_requests "
        "WHERE community_id = %s AND user_id = %s AND status = 'pending'",
        (it, sofya),
    ).fetchone()
    if request is not None:
        with conn.transaction():
            conn.execute(
                "UPDATE forway.join_requests SET status = 'approved', reviewed_by = %s, "
                'reviewed_at = now() WHERE request_id = %s',
                (maria, request[0]),
            )
            conn.execute(
                "INSERT INTO forway.community_members (community_id, user_id, status) "
                'VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
                (it, sofya, 'active'),
            )
            conn.execute(
                "INSERT INTO forway.member_roles (community_id, user_id, role_id, assigned_by) "
                "SELECT %s, %s, role_id, %s FROM forway.roles WHERE role_code = 'member' "
                'ON CONFLICT DO NOTHING',
                (it, sofya, maria),
            )
        details_req = 'заявка одобрена Марией'
    else:
        details_req = 'заявка уже была одобрена ранее (idempotent)'

    sofya_member = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM forway.community_members "
        "WHERE community_id = %s AND user_id = %s AND status = 'active')",
        (it, sofya),
    ).fetchone()[0]
    checks['Софья участник'] = sofya_member is True

    darya_roles = sorted(
        row[0] for row in conn.execute(
            'SELECT r.role_code FROM forway.member_roles mr '
            'JOIN forway.roles r ON r.role_id = mr.role_id '
            'WHERE mr.community_id = %s AND mr.user_id = %s',
            (it, darya),
        ).fetchall()
    )
    checks['Дарья ровно 2 роли (analyst+member)'] = darya_roles == ['analyst', 'member']

    checks.update({
        'Иван task.create': has(ivan, 'task.create') is True,
        'Иван task.delete': has(ivan, 'task.delete') is False,
        'Дарья data.export': has(darya, 'data.export') is True,
        'Дарья task.create': has(darya, 'task.create') is False,
        'Софья task.create': has(sofya, 'task.create') is False,
    })

    failed = [name for name, ok in checks.items() if not ok]
    report('4.2.2 (ФТ-05/06/19)', not failed,
           f'{details_req}; ' + (f'не сошлось: {failed}' if failed else 'все проверки прав выполнены'))


# ---------------------------------------------------------------------------
# §4.2.3 (ФТ-08/09/14) — задачи через триггеры: исполнитель, история, completed_at
# ---------------------------------------------------------------------------

def step_423() -> None:
    ok_flags: dict[str, bool] = {}
    with psycopg.connect(DB_DSN, autocommit=True) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        conn.execute('SET search_path = forway, public')  # триггерам без SET search_path
        _ivan = user_id(conn, 'ivan.petrov@example.com')
        conn.execute(f"SET app.user_id = '{_ivan}'")
        it = community_id(conn, 'it-bayt')
        hack = conn.execute(
            "SELECT project_id FROM forway.projects WHERE community_id = %s "
            "AND name LIKE 'Хакатон%%' AND created_at < %s",
            (it, VERIFY_START),
        ).fetchone()[0]
        sofya = user_id(conn, 'sofya.kuznetsova@example.com')
        polina = user_id(conn, 'polina.zaytseva@example.com')
        ivan = user_id(conn, 'ivan.petrov@example.com')

        position = conn.execute(
            "SELECT coalesce(max(position), 0) + 1 FROM forway.tasks "
            "WHERE project_id = %s AND status = 'todo'",
            (hack,),
        ).fetchone()[0]

        # INSERT корректной задачи → ок (триггеры включены)
        task_id = conn.execute(
            'INSERT INTO forway.tasks (project_id, title, priority, assignee_id, reporter_id, '
            'status, position) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING task_id',
            (hack, 'Подготовить чек-лист для жюри', 'high', sofya, ivan, 'todo', position),
        ).fetchone()[0]
        ok_flags['insert задачи (assignee=Софья)'] = task_id > 0

        # INSERT с чужим исполнителем → EXCEPTION триггера
        try:
            conn.execute(
                'INSERT INTO forway.tasks (project_id, title, priority, assignee_id, reporter_id, '
                "status, position) VALUES (%s, 'Чужая задача', 'low', %s, %s, 'todo', %s)",
                (hack, polina, ivan, position + 1),
            )
            ok_flags['чужак-исполнитель отклонён'] = False
        except Exception as exc:  # psycopg.errors.CheckViolation
            ok_flags['чужак-исполнитель отклонён'] = (
                'не является участником сообщества проекта' in str(exc)
            )

        # Две смены статуса todo→in_progress→done
        conn.execute(
            "UPDATE forway.tasks SET status = 'in_progress' WHERE task_id = %s", (task_id,)
        )
        conn.execute(
            "UPDATE forway.tasks SET status = 'done' WHERE task_id = %s", (task_id,)
        )

        history = conn.execute(
            'SELECT old_status, new_status, changed_by FROM forway.task_status_history '
            'WHERE task_id = %s AND old_status IS NOT NULL ORDER BY history_id',
            (task_id,),
        ).fetchall()
        expected = [('todo', 'in_progress', ivan), ('in_progress', 'done', ivan)]
        ok_flags['история: 2 записи changed_by=Иван'] = (
            [(r[0], r[1], r[2]) for r in history] == expected
        )

        changes = conn.execute(
            "SELECT details FROM forway.activity_log WHERE community_id = %s "
            "AND action_type = 'task_status_changed' AND entity_id = %s "
            'AND created_at >= %s ORDER BY activity_id',
            (it, task_id, VERIFY_START),
        ).fetchall()
        ok_flags['activity task_status_changed from/to'] = sorted(
            tuple(sorted((r[0] or {}).items())) for r in changes
        ) == sorted([(('from', 'todo'), ('to', 'in_progress')),
                     (('from', 'in_progress'), ('to', 'done'))])

        completed_at = conn.execute(
            'SELECT completed_at, status FROM forway.tasks WHERE task_id = %s', (task_id,)
        ).fetchone()
        ok_flags['completed_at заполнен'] = completed_at[0] is not None and completed_at[1] == 'done'

    failed = [name for name, ok in ok_flags.items() if not ok]
    report('4.2.3 (ФТ-08/09/14)', not failed,
           f'задача id={task_id}; ' + (f'не сошлось: {failed}' if failed else 'все проверки выполнены'))
    return task_id


# ---------------------------------------------------------------------------
# §4.2.4 (ФТ-10/13) — комментарии и голосование через триггеры
# ---------------------------------------------------------------------------

def step_424(task_id: int) -> None:
    ok_flags: dict[str, bool] = {}
    with psycopg.connect(DB_DSN, autocommit=True) as conn:
        conn.execute('SET search_path = forway, public')
        _maria = user_id(conn, 'maria.kovalyova@example.com')
        conn.execute(f"SET app.user_id = '{_maria}'")
        it = community_id(conn, 'it-bayt')
        maria = user_id(conn, 'maria.kovalyova@example.com')
        meetup = conn.execute(
            "SELECT idea_id FROM forway.ideas WHERE community_id = %s "
            "AND title LIKE 'Еженедельные митапы%%' AND created_at < %s",
            (it, VERIFY_START),
        ).fetchone()[0]

        # Комментарий к задаче §4.2.3 → ок
        conn.execute(
            'INSERT INTO forway.comments (task_id, author_id, body) VALUES (%s, %s, %s)',
            (task_id, maria, 'Чек-лист полный, всё по полочкам. Берём в работу.'),
        )
        comment = conn.execute(
            'SELECT count(*) FROM forway.comments WHERE task_id = %s AND author_id = %s',
            (task_id, maria),
        ).fetchone()[0]
        ok_flags['комментарий добавлен'] = comment == 1

        # Голос Марии «за» → ок
        conn.execute(
            'INSERT INTO forway.votes (idea_id, user_id, value) VALUES (%s, %s, 1)',
            (meetup, maria),
        )
        # Повторный голос → unique (ux_votes_idea_user)
        try:
            conn.execute(
                'INSERT INTO forway.votes (idea_id, user_id, value) VALUES (%s, %s, 1)',
                (meetup, maria),
            )
            ok_flags['повторный голос отклонён'] = False
        except UniqueViolation:
            ok_flags['повторный голос отклонён'] = True

        # Рейтинг идеи = сумма голосов (в сиде 0 голосов у митапов)
        votes_up, rating = conn.execute(
            'SELECT count(*) FILTER (WHERE value = 1), coalesce(sum(value), 0) '
            'FROM forway.votes WHERE idea_id = %s',
            (meetup,),
        ).fetchone()
        ok_flags['votes_up=1'] = votes_up == 1
        ok_flags['rating=1'] = rating == 1

    failed = [name for name, ok in ok_flags.items() if not ok]
    report('4.2.4 (ФТ-10/13)', not failed,
           'идея «Еженедельные митапы»: votes_up=1, rating=1; '
           + (f'не сошлось: {failed}' if failed else 'все проверки выполнены'))


# ---------------------------------------------------------------------------
# §4.2.5 (ФТ-19, RLS) — от роли forway_app: видимость проектов и запрет DELETE
# ---------------------------------------------------------------------------

def step_425() -> None:
    ok_flags: dict[str, bool] = {}
    with psycopg.connect(APP_DSN, autocommit=True) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        it = community_id(conn, 'it-bayt')
        vol = community_id(conn, 'shag-navstrechu')

        _polina = user_id(conn, 'polina.zaytseva@example.com')
        conn.execute(f"SET app.user_id = '{_polina}'")
        rows = conn.execute('SELECT community_id FROM forway.projects').fetchall()
        ok_flags['Полина видит 2 проекта'] = len(rows) == 2 and all(r[0] == vol for r in rows)

        _kirill = user_id(conn, 'kirill.sokolov@example.com')
        conn.execute(f"SET app.user_id = '{_kirill}'")
        count_kirill = conn.execute('SELECT count(*) FROM forway.projects').fetchone()[0]
        ok_flags['Кирилл видит 4 проекта'] = count_kirill == 4

        try:
            conn.execute('DELETE FROM forway.activity_log')
            ok_flags['DELETE activity_log запрещён'] = False
        except InsufficientPrivilege:
            ok_flags['DELETE activity_log запрещён'] = True

    failed = [name for name, ok in ok_flags.items() if not ok]
    report('4.2.5 (ФТ-19, RLS)', not failed,
           'forway_app: Полина=2 проекта (только ВЦ), Кирилл=4; '
           + (f'не сошлось: {failed}' if failed else 'DELETE activity_log отклонён'))


# ---------------------------------------------------------------------------
# §4.2.6 (ФТ-15–17) — индекс здоровья, прогресс проектов, сегменты
# ---------------------------------------------------------------------------

def health_components(conn, cid: int) -> dict:
    today = conn.execute('SELECT current_date').fetchone()[0]
    a = conn.execute(
        'SELECT count(DISTINCT a.user_id) FROM forway.activity_log a '
        'JOIN forway.community_members cm USING (community_id, user_id) '
        "WHERE a.community_id = %s AND cm.status = 'active' "
        'AND a.created_at::date BETWEEN current_date - 13 AND current_date',
        (cid,),
    ).fetchone()[0]
    t = conn.execute(
        'SELECT count(*) FILTER (WHERE tk.completed_at::date <= tk.due_date), count(*) '
        'FROM forway.tasks tk JOIN forway.projects p USING (project_id) '
        'WHERE p.community_id = %s AND tk.due_date BETWEEN current_date - 29 AND current_date',
        (cid,),
    ).fetchone()
    e = conn.execute(
        'SELECT count(DISTINCT a.user_id) FROM forway.activity_log a '
        'JOIN forway.community_members cm USING (community_id, user_id) '
        "WHERE a.community_id = %s AND cm.status = 'active' "
        "AND a.action_type IN ('comment_added','chat_message','vote_cast','idea_created') "
        'AND a.created_at::date BETWEEN current_date - 29 AND current_date',
        (cid,),
    ).fetchone()[0]
    prev = conn.execute(
        'SELECT count(DISTINCT user_id) FROM forway.activity_log '
        'WHERE community_id = %s AND created_at::date '
        'BETWEEN current_date - 59 AND current_date - 30',
        (cid,),
    ).fetchone()[0]
    r = conn.execute(
        'SELECT count(DISTINCT cur.user_id) FROM forway.activity_log cur '
        'WHERE cur.community_id = %s AND cur.created_at::date '
        'BETWEEN current_date - 29 AND current_date '
        'AND EXISTS (SELECT 1 FROM forway.activity_log pr WHERE pr.community_id = %s '
        'AND pr.user_id = cur.user_id AND pr.created_at::date '
        'BETWEEN current_date - 59 AND current_date - 30)',
        (cid, cid),
    ).fetchone()[0]
    return {'A': a, 'T': t, 'E': e, 'R': (r, prev)}


def health_index(conn, cid: int) -> Decimal:
    return conn.execute(
        'SELECT (forway.fn_calc_health(%s)).health_index', (cid,)
    ).fetchone()[0]


def step_426(conn) -> None:
    it = community_id(conn, 'it-bayt')
    vol = community_id(conn, 'shag-navstrechu')
    alexey = user_id(conn, 'alexey.volkov@example.com')

    ok_it = health_index(conn, it) == Decimal('76.59')
    ok_vol = health_index(conn, vol) == Decimal('75.00')

    c_it = health_components(conn, it)
    c_vol = health_components(conn, vol)
    print(f'    IT-клуб:        A={c_it["A"]}/9, T={c_it["T"][0]}/{c_it["T"][1]}, '
          f'E={c_it["E"]}/9, R={c_it["R"][0]}/{c_it["R"][1]} → {health_index(conn, it)}')
    print(f'    Волонтёрский:   A={c_vol["A"]}/6, T={c_vol["T"][0]}/{c_vol["T"][1]}, '
          f'E={c_vol["E"]}/6, R={c_vol["R"][0]}/{c_vol["R"][1]} → {health_index(conn, vol)}')

    print('    v_project_progress:')
    for row in conn.execute(
        'SELECT project, tasks_total, tasks_done, tasks_overdue, done_percent '
        'FROM forway.v_project_progress ORDER BY community_id, project_id'
    ).fetchall():
        print(f'      {row[0]}: всего={row[1]}, done={row[2]}, просрочено={row[3]}, {row[4]}%')

    segments = conn.execute(
        'SELECT user_id, display_name, days_cur, days_prev, segment, churn_risk '
        'FROM forway.v_member_segments ORDER BY community_id, days_cur DESC, user_id'
    ).fetchall()
    print('    v_member_segments:')
    for row in segments:
        print(f'      {row[1]}: days_cur={row[2]}, days_prev={row[3]}, '
              f'сегмент={row[4]}, риск={row[5]}')
    alexey_row = next((r for r in segments if r[0] == alexey), None)
    ok_alexey = alexey_row is not None and alexey_row[4] == 'Неактивный' and alexey_row[5] == 'Высокий'

    report('4.2.6 (ФТ-15–17)', ok_it and ok_vol and ok_alexey,
           (f'ИЗ IT={health_index(conn, it)} (ожидание 76.59), '
            f'ИЗ ВЦ={health_index(conn, vol)} (ожидание 75.00), '
            f'Алексей: сегмент={alexey_row[4] if alexey_row else "—"}, '
            f'риск={alexey_row[5] if alexey_row else "—"}'))


# ---------------------------------------------------------------------------
# §4.2.7 (ФТ-18) — экспорт задач в CSV + журналирование в exports
# ---------------------------------------------------------------------------

def step_427(conn) -> None:
    it = community_id(conn, 'it-bayt')
    darya = user_id(conn, 'darya.orlova@example.com')

    rows = conn.execute(
        'SELECT t.task_id, p.name, t.title, t.status::text, t.priority::text, '
        '       coalesce(au.display_name, \'\'), t.due_date, t.created_at::date, '
        '       t.completed_at::date '
        'FROM forway.tasks t JOIN forway.projects p USING (project_id) '
        'LEFT JOIN forway.users au ON au.user_id = t.assignee_id '
        'WHERE p.community_id = %s AND t.created_at < %s '
        'ORDER BY t.task_id',
        (it, VERIFY_START),
    ).fetchall()

    fd, path = tempfile.mkstemp(prefix='forway-tasks-', suffix='.csv')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as fh:
            writer = csv.writer(fh, delimiter=',')
            writer.writerow(['id', 'проект', 'название', 'статус', 'приоритет',
                             'исполнитель', 'срок', 'создана', 'выполнена'])
            writer.writerows(rows)
        with open(path, encoding='utf-8') as fh:
            data_lines = sum(1 for _ in fh) - 1
    finally:
        os.unlink(path)

    ok_rows = len(rows) == 18 and data_lines == 18

    with conn.transaction():
        conn.execute(
            'INSERT INTO forway.exports (community_id, user_id, export_type, file_format, '
            "rows_count) VALUES (%s, %s, 'tasks', 'csv', %s)",
            (it, darya, len(rows)),
        )
        record = conn.execute(
            'SELECT user_id, export_type, file_format, rows_count FROM forway.exports '
            'WHERE community_id = %s AND user_id = %s ORDER BY export_id DESC LIMIT 1',
            (it, darya),
        ).fetchone()
    ok_record = record == (darya, 'tasks', 'csv', 18)

    report('4.2.7 (ФТ-18)', ok_rows and ok_record,
           f'CSV: строк данных {data_lines} (ожидание 18), запись в exports={record}')


# ---------------------------------------------------------------------------

def main() -> None:
    print('Верификация контрольного примера ТЗ §4.2')
    print(f'Граница «сид/верификация»: {VERIFY_START.isoformat()}')
    print()
    with psycopg.connect(DB_DSN) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        step_421(conn)
        step_422(conn)
    task_id = step_423()
    step_424(task_id)
    step_425()
    with psycopg.connect(DB_DSN) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        step_426(conn)
        step_427(conn)

        # Финальный контроль: ИЗ не изменились после всех мутаций
        it = community_id(conn, 'it-bayt')
        vol = community_id(conn, 'shag-navstrechu')
        iz_it = health_index(conn, it)
        iz_vol = health_index(conn, vol)
        ok_final = iz_it == Decimal('76.59') and iz_vol == Decimal('75.00')
        report('финальный пересчёт ИЗ', ok_final,
               f'после всех мутаций: IT={iz_it}, ВЦ={iz_vol} (ожидание 76.59 и 75.00)')

    print()
    if failures:
        print(f'ИТОГ: провалены шаги: {", ".join(failures)}')
        sys.exit(1)
    print('ИТОГ: все шаги §4.2.1–§4.2.7 пройдены успешно.')
    sys.exit(0)


if __name__ == '__main__':
    try:
        main()
    except psycopg.Error as exc:
        print(f'Ошибка базы данных: {exc}', file=sys.stderr)
        sys.exit(1)
