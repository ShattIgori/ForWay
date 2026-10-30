-- ForWay: функции, триггеры и представления
SET search_path = forway;

-- Идентификатор текущего пользователя приложения (передаётся сервером)
CREATE FUNCTION fn_current_user_id() RETURNS bigint
LANGUAGE sql STABLE AS $$
    SELECT nullif(current_setting('app.user_id', true), '')::bigint
$$;

-- Проверка права пользователя в сообществе
CREATE FUNCTION fn_has_permission(p_user bigint, p_community bigint, p_permission varchar) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = forway AS $$
    SELECT EXISTS (
        SELECT 1
        FROM member_roles mr
        JOIN community_members cm USING (community_id, user_id)
        JOIN role_permissions rp ON rp.role_id = mr.role_id
        JOIN permissions p ON p.permission_id = rp.permission_id
        WHERE mr.user_id = p_user
          AND mr.community_id = p_community
          AND cm.status = 'active'
          AND p.permission_code = p_permission
    )
$$;

-- Проверка членства (используется политиками RLS)
CREATE FUNCTION fn_is_member(p_community bigint) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = forway AS $$
    SELECT EXISTS (
        SELECT 1 FROM community_members
        WHERE community_id = p_community
          AND user_id = fn_current_user_id()
          AND status = 'active'
    )
$$;

-- Исполнитель задачи должен быть участником сообщества проекта
CREATE FUNCTION tf_tasks_check_assignee() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.assignee_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM projects p
        JOIN community_members cm ON cm.community_id = p.community_id
        WHERE p.project_id = NEW.project_id
          AND cm.user_id = NEW.assignee_id
          AND cm.status = 'active'
    ) THEN
        RAISE EXCEPTION 'Исполнитель % не является участником сообщества проекта %', NEW.assignee_id, NEW.project_id USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_tasks_check_assignee
BEFORE INSERT OR UPDATE OF assignee_id, project_id ON tasks
FOR EACH ROW EXECUTE FUNCTION tf_tasks_check_assignee();

-- Отметки времени при изменении задачи
CREATE FUNCTION tf_tasks_touch() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        NEW.completed_at := CASE WHEN NEW.status = 'done' THEN now() END;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_tasks_touch
BEFORE UPDATE ON tasks
FOR EACH ROW EXECUTE FUNCTION tf_tasks_touch();

-- История статусов задачи
CREATE FUNCTION tf_tasks_status_history() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO task_status_history (task_id, old_status, new_status, changed_by)
        VALUES (NEW.task_id, CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END, NEW.status, coalesce(fn_current_user_id(), NEW.reporter_id));
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER trg_tasks_status_history
AFTER INSERT OR UPDATE OF status ON tasks
FOR EACH ROW EXECUTE FUNCTION tf_tasks_status_history();

-- Универсальная регистрация активности
CREATE FUNCTION tf_log_activity() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = forway AS $$
DECLARE
    v_community bigint;
    v_user bigint;
    v_action varchar(40);
    v_entity bigint;
    v_details jsonb;
BEGIN
    CASE TG_TABLE_NAME
    WHEN 'tasks' THEN
        SELECT community_id INTO v_community FROM projects WHERE project_id = NEW.project_id;
        v_entity := NEW.task_id;
        IF TG_OP = 'INSERT' THEN
            v_action := 'task_created';
            v_user := NEW.reporter_id;
            v_details := jsonb_build_object('title', NEW.title);
        ELSE
            v_action := 'task_status_changed';
            v_user := coalesce(fn_current_user_id(), NEW.assignee_id);
            v_details := jsonb_build_object('from', OLD.status, 'to', NEW.status);
        END IF;
    WHEN 'comments' THEN
        SELECT p.community_id INTO v_community FROM tasks t
        JOIN projects p USING (project_id) WHERE t.task_id = NEW.task_id;
        v_action := 'comment_added'; v_user := NEW.author_id; v_entity := NEW.task_id;
    WHEN 'chat_messages' THEN
        v_community := NEW.community_id; v_action := 'chat_message';
        v_user := NEW.author_id; v_entity := NEW.message_id;
    WHEN 'votes' THEN
        SELECT community_id INTO v_community FROM ideas WHERE idea_id = NEW.idea_id;
        v_action := 'vote_cast'; v_user := NEW.user_id; v_entity := NEW.idea_id;
    WHEN 'ideas' THEN
        v_community := NEW.community_id; v_action := 'idea_created';
        v_user := NEW.author_id; v_entity := NEW.idea_id;
    WHEN 'events' THEN
        v_community := NEW.community_id; v_action := 'event_created';
        v_user := NEW.creator_id; v_entity := NEW.event_id;
    END CASE;

    INSERT INTO activity_log (community_id, user_id, action_type, entity_type, entity_id, details)
    VALUES (v_community, v_user, v_action, TG_TABLE_NAME, v_entity, v_details);
    RETURN NULL;
END $$;

CREATE TRIGGER trg_tasks_activity AFTER INSERT OR UPDATE OF status ON tasks
FOR EACH ROW WHEN (pg_trigger_depth() < 2) EXECUTE FUNCTION tf_log_activity();
CREATE TRIGGER trg_comments_activity AFTER INSERT ON comments
FOR EACH ROW EXECUTE FUNCTION tf_log_activity();
CREATE TRIGGER trg_chat_activity AFTER INSERT ON chat_messages
FOR EACH ROW EXECUTE FUNCTION tf_log_activity();
CREATE TRIGGER trg_votes_activity AFTER INSERT ON votes
FOR EACH ROW EXECUTE FUNCTION tf_log_activity();
CREATE TRIGGER trg_ideas_activity AFTER INSERT ON ideas
FOR EACH ROW EXECUTE FUNCTION tf_log_activity();
CREATE TRIGGER trg_events_activity AFTER INSERT ON events
FOR EACH ROW EXECUTE FUNCTION tf_log_activity();

-- Прогресс проектов
CREATE VIEW v_project_progress AS
SELECT p.community_id, p.project_id, p.name AS project,
       count(t.task_id) AS tasks_total,
       count(t.task_id) FILTER (WHERE t.status = 'done') AS tasks_done,
       count(t.task_id) FILTER (WHERE t.status <> 'done' AND t.due_date < current_date) AS tasks_overdue,
       round(100.0 * count(t.task_id) FILTER (WHERE t.status = 'done') / nullif(count(t.task_id), 0), 1) AS done_percent
FROM projects p
LEFT JOIN tasks t USING (project_id)
GROUP BY p.community_id, p.project_id, p.name;

-- Сегментация участников и риск снижения вовлечённости
CREATE VIEW v_member_segments AS
WITH days AS (
    SELECT cm.community_id, cm.user_id,
           count(DISTINCT a.created_at::date) FILTER (WHERE a.created_at >= current_date - 29) AS days_cur,
           count(DISTINCT a.created_at::date) FILTER (WHERE a.created_at >= current_date - 59 AND a.created_at < current_date - 29) AS days_prev,
           max(a.created_at) AS last_activity
    FROM community_members cm
    LEFT JOIN activity_log a ON a.community_id = cm.community_id AND a.user_id = cm.user_id AND a.created_at >= current_date - 59
    WHERE cm.status = 'active'
    GROUP BY cm.community_id, cm.user_id
)
SELECT d.community_id, d.user_id, u.display_name, d.days_cur, d.days_prev,
       d.last_activity::date AS last_activity,
       CASE WHEN d.days_cur >= 10 THEN 'Ядро'
            WHEN d.days_cur >= 4 THEN 'Активный'
            WHEN d.days_cur >= 1 THEN 'Наблюдатель'
            ELSE 'Неактивный' END AS segment,
       CASE WHEN d.days_prev > 0 AND d.days_cur = 0 THEN 'Высокий'
            WHEN d.days_prev >= 4 AND d.days_cur * 2 <= d.days_prev THEN 'Высокий'
            WHEN d.days_cur * 4 < d.days_prev * 3 THEN 'Средний'
            ELSE 'Низкий' END AS churn_risk
FROM days d JOIN users u USING (user_id);

-- Расчёт индекса здоровья сообщества за 30 дней
CREATE FUNCTION fn_calc_health(p_community bigint, p_end date DEFAULT current_date) RETURNS health_metrics
LANGUAGE plpgsql SECURITY DEFINER SET search_path = forway AS $$
DECLARE
    v_start date := p_end - 29;
    n integer; a numeric; t numeric; e numeric; r numeric; prev integer; res health_metrics;
BEGIN
    SELECT count(*) INTO n FROM community_members WHERE community_id = p_community AND status = 'active';
    IF n = 0 THEN RAISE EXCEPTION 'В сообществе % нет участников', p_community; END IF;

    -- A: доля участников, активных за последние 14 дней
    SELECT count(DISTINCT a.user_id)::numeric / n INTO a
    FROM activity_log a JOIN community_members cm USING (community_id, user_id)
    WHERE a.community_id = p_community AND cm.status = 'active'
      AND a.created_at::date BETWEEN p_end - 13 AND p_end;

    -- T: доля задач со сроком в периоде, выполненных в срок
    SELECT coalesce(avg(CASE WHEN tk.completed_at::date <= tk.due_date THEN 1 ELSE 0 END), 1) INTO t
    FROM tasks tk JOIN projects p USING (project_id)
    WHERE p.community_id = p_community AND tk.due_date BETWEEN v_start AND p_end;

    -- E: доля участников, участвовавших в обсуждениях и голосованиях
    SELECT count(DISTINCT a.user_id)::numeric / n INTO e
    FROM activity_log a JOIN community_members cm USING (community_id, user_id)
    WHERE a.community_id = p_community AND cm.status = 'active'
      AND a.action_type IN ('comment_added', 'chat_message', 'vote_cast', 'idea_created')
      AND a.created_at::date BETWEEN v_start AND p_end;

    -- R: удержание участников, активных в предыдущем периоде
    SELECT count(DISTINCT user_id) INTO prev FROM activity_log
    WHERE community_id = p_community AND created_at::date BETWEEN v_start - 30 AND v_start - 1;

    SELECT CASE WHEN prev = 0 THEN 1 ELSE count(DISTINCT cur.user_id)::numeric / prev END INTO r
    FROM activity_log cur
    WHERE cur.community_id = p_community AND cur.created_at::date BETWEEN v_start AND p_end
      AND EXISTS (SELECT 1 FROM activity_log pr WHERE pr.community_id = p_community AND pr.user_id = cur.user_id AND pr.created_at::date BETWEEN v_start - 30 AND v_start - 1);

    INSERT INTO health_metrics (community_id, period_start, period_end, members_total, active_share, ontime_share, engagement_share, retention_share, health_index)
    VALUES (p_community, v_start, p_end, n, a, t, e, r, round(100 * (0.30 * a + 0.30 * t + 0.20 * e + 0.20 * r), 2))
    ON CONFLICT (community_id, period_end) DO UPDATE SET
        members_total = EXCLUDED.members_total, active_share = EXCLUDED.active_share,
        ontime_share = EXCLUDED.ontime_share, engagement_share = EXCLUDED.engagement_share,
        retention_share = EXCLUDED.retention_share, health_index = EXCLUDED.health_index,
        calculated_at = now()
    RETURNING * INTO res;

    RETURN res;
END $$;
