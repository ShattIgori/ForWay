#!/usr/bin/env python
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'forway_backend.settings')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
django.setup()

from core.models import User, Community, Project, Idea, Branch, Task, Commit, CommunityRole
from core.views import create_commit

# Очистка
Commit.objects.all().delete()
Task.objects.all().delete()
Branch.objects.all().delete()
Idea.objects.all().delete()
Project.objects.all().delete()
Community.objects.all().delete()
User.objects.filter(username__in=['testuser', 'admin']).delete()

# Создаём пользователей
admin = User.objects.create_user('admin', 'admin@test.com', 'admin123')
user1 = User.objects.create_user('testuser', 'test@test.com', 'test123')

# Создаём сообщество
comm = Community.objects.create(name='Test Community', description='Тестовое сообщество', owner=admin)
comm.members.add(admin, user1)
# Создаём роли
CommunityRole.objects.create(user=admin, community=comm, role='owner')
CommunityRole.objects.create(user=user1, community=comm, role='admin')

# Создаём проект
proj = Project.objects.create(name='Test Project', description='Тестовый проект', community=comm)

# Создаём идеи
idea1 = Idea.objects.create(title='Сделать лендинг', description='Сверстать главную страницу', project=proj, status='completed')
idea2 = Idea.objects.create(title='Настроить базу', description='Подключить SQLite', project=proj, status='active')
idea3 = Idea.objects.create(title='Написать API', description='Эндпоинты для задач', project=proj, status='active')

# Создаём ветки
branch1 = Branch.objects.create(title='Основной вольер', description='Для собак', idea=idea1, status='completed')
branch2 = Branch.objects.create(title='Вольер для крупных пород', description='Усиленный', idea=idea1, status='active')
branch3 = Branch.objects.create(title='Настройка сервера', description='Запуск', idea=idea2, status='completed')

# Создаём задачи
t1 = Task.objects.create(title='Сверстать главную', description='HTML/CSS', project=proj, branch=branch1, assignee=admin, priority='high', status='done')
t2 = Task.objects.create(title='Подключить базу', description='MySQL', project=proj, branch=branch3, assignee=user1, priority='medium', status='done')
t3 = Task.objects.create(title='Написать эндпоинты', description='REST API', project=proj, branch=branch3, assignee=admin, priority='high', status='in_progress')
t4 = Task.objects.create(title='Усилить фундамент', description='Бетон', project=proj, branch=branch2, assignee=user1, priority='high', status='todo')

# Создаём коммиты через create_commit (с цепочками)
create_commit(admin, 'community_created', 'community', comm.id, comm.name, community=comm)
create_commit(admin, 'community_joined', 'community', comm.id, comm.name, community=comm)
create_commit(user1, 'community_joined', 'community', comm.id, comm.name, community=comm)
create_commit(admin, 'project_created', 'project', proj.id, proj.name, community=comm)
create_commit(admin, 'idea_created', 'idea', idea1.id, idea1.title, community=comm)
create_commit(admin, 'branch_created', 'branch', branch1.id, branch1.title, community=comm)
create_commit(admin, 'task_created', 'task', t1.id, t1.title, community=comm)
create_commit(admin, 'task_status_changed', 'task', t1.id, t1.title, 'Статус: done', community=comm)
create_commit(user1, 'task_created', 'task', t2.id, t2.title, community=comm)
create_commit(admin, 'task_created', 'task', t3.id, t3.title, community=comm)
create_commit(admin, 'task_commented', 'task', t1.id, t1.title, 'Готово!', community=comm)
create_commit(admin, 'idea_created', 'idea', idea2.id, idea2.title, community=comm)
create_commit(admin, 'branch_created', 'branch', branch3.id, branch3.title, community=comm)
create_commit(admin, 'idea_created', 'idea', idea3.id, idea3.title, community=comm)
create_commit(admin, 'branch_created', 'branch', branch2.id, branch2.title, community=comm)
create_commit(user1, 'task_created', 'task', t4.id, t4.title, community=comm)

print('Тестовые данные созданы!')
print('Логин: admin / admin123')
print('Или:  testuser / test123')