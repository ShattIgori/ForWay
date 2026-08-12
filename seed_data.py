"""
Скрипт для заполнения базы данных тестовыми данными.
Запуск: python manage.py shell < seed_data.py
"""
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'forway_backend.settings')
django.setup()

from django.utils import timezone
from datetime import timedelta
from core.models import User, Community, Project, Task, TaskComment, ChatMessage, Event

print("Создание тестовых данных...")

# Пользователи
users_data = [
    ('admin', 'admin@forway.ru', 'admin123', True),
    ('alice', 'alice@forway.ru', 'pass1234', False),
    ('bob', 'bob@forway.ru', 'pass1234', False),
    ('carol', 'carol@forway.ru', 'pass1234', False),
]

users = []
for username, email, password, is_staff in users_data:
    user, created = User.objects.get_or_create(username=username, defaults={'email': email, 'is_staff': is_staff, 'is_superuser': is_staff})
    if created:
        user.set_password(password)
        user.save()
        print(f"  Создан пользователь: {username}")
    users.append(user)

admin_user, alice, bob, carol = users

# Сообщества
comm1, _ = Community.objects.get_or_create(
    name='Команда разработки',
    defaults={'description': 'Основная команда разработчиков платформы ForWay', 'owner': admin_user}
)
comm1.members.add(admin_user, alice, bob, carol)

comm2, _ = Community.objects.get_or_create(
    name='Дизайн и UX',
    defaults={'description': 'Команда дизайнеров и UX-специалистов', 'owner': alice}
)
comm2.members.add(alice, carol)

comm3, _ = Community.objects.get_or_create(
    name='Маркетинг',
    defaults={'description': 'Маркетинговый отдел и продвижение продукта', 'owner': bob}
)
comm3.members.add(bob, carol)

print("  Созданы сообщества")

# Проекты
proj1, _ = Project.objects.get_or_create(name='Бэкенд API v2', defaults={'description': 'Разработка REST API второй версии', 'community': comm1})
proj2, _ = Project.objects.get_or_create(name='Мобильное приложение', defaults={'description': 'iOS и Android приложение', 'community': comm1})
proj3, _ = Project.objects.get_or_create(name='Редизайн интерфейса', defaults={'description': 'Полный редизайн пользовательского интерфейса', 'community': comm2})

print("  Созданы проекты")

# Задачи
tasks_data = [
    (proj1, 'Реализовать аутентификацию JWT', 'Добавить JWT токены для API', 'done', 'high', admin_user),
    (proj1, 'Написать документацию API', 'Swagger/OpenAPI документация', 'in_progress', 'medium', alice),
    (proj1, 'Оптимизировать запросы к БД', 'Добавить индексы и оптимизировать ORM', 'todo', 'high', bob),
    (proj1, 'Написать unit-тесты', 'Покрытие тестами не менее 80%', 'todo', 'medium', carol),
    (proj2, 'Дизайн экранов онбординга', 'Разработать 5 экранов онбординга', 'done', 'high', alice),
    (proj2, 'Интеграция push-уведомлений', 'Firebase Cloud Messaging', 'in_progress', 'high', bob),
    (proj2, 'Экран профиля пользователя', 'Редактирование профиля', 'todo', 'medium', carol),
    (proj3, 'Создать дизайн-систему', 'Компоненты и стили', 'in_progress', 'high', alice),
    (proj3, 'Прототип главной страницы', 'Figma прототип', 'done', 'medium', carol),
    (proj3, 'Тестирование юзабилити', 'Провести 5 интервью', 'todo', 'low', alice),
]

for project, title, description, status, priority, assignee in tasks_data:
    task, created = Task.objects.get_or_create(
        title=title,
        project=project,
        defaults={'description': description, 'status': status, 'priority': priority, 'assignee': assignee}
    )
    if created:
        # Add a comment
        TaskComment.objects.create(task=task, author=assignee, text=f'Начал работу над задачей "{title}"')

print("  Созданы задачи")

# Сообщения в чате
chat_msgs = [
    (comm1, admin_user, 'Всем привет! Начинаем новый спринт.'),
    (comm1, alice, 'Отлично! Я возьму задачу по документации.'),
    (comm1, bob, 'Займусь оптимизацией запросов к БД.'),
    (comm1, carol, 'Готова к работе! Напишу тесты.'),
    (comm2, alice, 'Дизайн-система почти готова, скоро покажу результаты.'),
    (comm2, carol, 'Жду с нетерпением!'),
]

for community, sender, text in chat_msgs:
    ChatMessage.objects.get_or_create(community=community, sender=sender, text=text)

print("  Созданы сообщения чата")

# События
events_data = [
    (comm1, 'Ретроспектива спринта', 'Обсуждение итогов спринта и планирование следующего', timezone.now() + timedelta(days=3), 'Zoom'),
    (comm1, 'Код-ревью сессия', 'Совместный разбор pull requests', timezone.now() + timedelta(days=7), 'Discord'),
    (comm2, 'Дизайн-ревью', 'Обсуждение новых макетов', timezone.now() + timedelta(days=5), 'Figma'),
    (comm3, 'Маркетинговая стратегия Q3', 'Планирование маркетинговых активностей', timezone.now() + timedelta(days=10), 'Конференц-зал А'),
]

for community, title, description, date_time, location in events_data:
    Event.objects.get_or_create(
        title=title,
        community=community,
        defaults={'description': description, 'date_time': date_time, 'location': location}
    )

print("  Созданы события")
print("\nТестовые данные успешно созданы!")
print("\nУчётные данные для входа:")
print("  admin / admin123  (суперпользователь)")
print("  alice / pass1234")
print("  bob   / pass1234")
print("  carol / pass1234")
