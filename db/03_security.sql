-- ForWay: роли СУБД, привилегии и политики защиты строк
SET search_path = forway;

CREATE ROLE forway_app LOGIN PASSWORD 'app_Pa55-change-me';
CREATE ROLE forway_analyst LOGIN PASSWORD 'an_Pa55-change-me';
CREATE ROLE forway_backup LOGIN BYPASSRLS PASSWORD 'bk_Pa55-change-me';

REVOKE ALL ON SCHEMA forway FROM PUBLIC;
GRANT USAGE ON SCHEMA forway TO forway_app, forway_analyst, forway_backup;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA forway TO forway_app;
REVOKE UPDATE, DELETE ON activity_log, task_status_history FROM forway_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA forway TO forway_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA forway TO forway_app;

GRANT SELECT ON v_project_progress, v_member_segments, health_metrics, communities, projects TO forway_analyst;
GRANT pg_read_all_data TO forway_backup;

-- Разделение данных по сообществам (Row-Level Security)
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ideas ENABLE ROW LEVEL SECURITY;
ALTER TABLE activity_log ENABLE ROW LEVEL SECURITY;

CREATE POLICY p_projects_member ON projects TO forway_app USING (fn_is_member(community_id));
CREATE POLICY p_tasks_member ON tasks TO forway_app USING (EXISTS (SELECT 1 FROM projects p WHERE p.project_id = tasks.project_id AND fn_is_member(p.community_id)));
CREATE POLICY p_chat_member ON chat_messages TO forway_app USING (fn_is_member(community_id));
CREATE POLICY p_events_member ON events TO forway_app USING (fn_is_member(community_id));
CREATE POLICY p_ideas_member ON ideas TO forway_app USING (fn_is_member(community_id));
CREATE POLICY p_activity_member ON activity_log TO forway_app USING (fn_is_member(community_id));
