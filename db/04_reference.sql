-- ForWay: справочники ролей, прав и матрица role_permissions (ТЗ §1.4.1)
SET search_path = forway;

INSERT INTO roles (role_id, role_code, role_name, rank) VALUES
    (1, 'owner',      'Владелец',      100),
    (2, 'admin',      'Администратор', 80),
    (3, 'moderator',  'Модератор',     60),
    (4, 'member',     'Участник',      20),
    (5, 'analyst',    'Аналитик',      40);

INSERT INTO permissions (permission_id, permission_code, description) VALUES
    (1,  'community.manage',  'Изменение параметров сообщества'),
    (2,  'members.manage',    'Приём заявок и исключение участников'),
    (3,  'roles.assign',      'Назначение ролей участникам'),
    (4,  'project.create',    'Создание и изменение проектов'),
    (5,  'task.create',       'Создание задач'),
    (6,  'task.update_any',   'Изменение любых задач'),
    (7,  'task.update_own',   'Изменение своих задач'),
    (8,  'task.delete',       'Удаление задач'),
    (9,  'comment.create',    'Комментирование задач'),
    (10, 'chat.write',        'Отправка сообщений в чат'),
    (11, 'chat.moderate',     'Удаление чужих сообщений чата'),
    (12, 'event.manage',      'Создание и изменение событий'),
    (13, 'idea.create',       'Предложение идей'),
    (14, 'vote.cast',         'Участие в голосованиях'),
    (15, 'analytics.view',    'Просмотр аналитического дашборда'),
    (16, 'data.export',       'Экспорт данных');

-- Матрица доступа из ТЗ §1.4.1
-- Владелец: все права
INSERT INTO role_permissions (role_id, permission_id)
SELECT 1, permission_id FROM permissions;

-- Администратор: всё, кроме community.manage
INSERT INTO role_permissions (role_id, permission_id)
SELECT 2, permission_id FROM permissions WHERE permission_code <> 'community.manage';

-- Модератор: project.create, task.create, task.update_any, task.update_own,
-- comment.create, chat.write, chat.moderate, event.manage, idea.create, vote.cast
INSERT INTO role_permissions (role_id, permission_id) VALUES
    (3, 4), (3, 5), (3, 6), (3, 7), (3, 9),
    (3, 10), (3, 11), (3, 12), (3, 13), (3, 14);

-- Участник: task.update_own, comment.create, chat.write, idea.create, vote.cast
INSERT INTO role_permissions (role_id, permission_id) VALUES
    (4, 7), (4, 9), (4, 10), (4, 13), (4, 14);

-- Аналитик: analytics.view, data.export
INSERT INTO role_permissions (role_id, permission_id) VALUES
    (5, 15), (5, 16);
