# Руководство разработчика ForWay

Данный документ содержит подробные инструкции по настройке окружения, развертыванию и архитектуре проекта ForWay.

## 1. Подготовка окружения

### 1.1. Установка системных зависимостей (Ubuntu/Debian)

Для работы с MySQL в Python необходимо установить системные библиотеки:

```bash
sudo apt-get update
sudo apt-get install -y python3-dev default-libmysqlclient-dev build-essential mysql-server
```

### 1.2. Настройка MySQL

1. Запустите службу MySQL:
   ```bash
   sudo service mysql start
   ```

2. Создайте базу данных и пользователя:
   ```bash
   sudo mysql -e "CREATE DATABASE IF NOT EXISTS forway_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
   sudo mysql -e "CREATE USER IF NOT EXISTS 'forway_user'@'localhost' IDENTIFIED BY 'forway_pass';"
   sudo mysql -e "GRANT ALL PRIVILEGES ON forway_db.* TO 'forway_user'@'localhost';"
   sudo mysql -e "FLUSH PRIVILEGES;"
   ```

## 2. Установка проекта

1. Создайте и активируйте виртуальное окружение:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. Установите Python-зависимости:
   ```bash
   pip install -r requirements.txt
   ```

3. Выполните миграции базы данных:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```

4. Заполните базу данных тестовыми данными:
   ```bash
   python seed_data.py
   ```

## 3. Запуск сервера

Для локальной разработки используйте встроенный сервер Django:

```bash
python manage.py runserver 0.0.0.0:8000
```

Приложение будет доступно по адресу: `http://localhost:8000`

## 4. Архитектура приложения

Проект построен по паттерну MVT (Model-View-Template) фреймворка Django.

### 4.1. Модели базы данных (`core/models.py`)

- `User` — кастомная модель пользователя, наследуемая от `AbstractUser`. Добавлено поле `avatar`.
- `Community` — сообщество. Связано с владельцем (`owner`) и участниками (`members` — ManyToMany).
- `Project` — проект внутри сообщества.
- `Task` — задача в проекте. Имеет статусы (`todo`, `in_progress`, `done`) и приоритеты.
- `TaskComment` — комментарии к задачам.
- `ChatMessage` — сообщения в чате сообщества.
- `Event` — события/встречи сообщества.

### 4.2. Представления и API (`core/views.py`)

В проекте используются два типа представлений:

1. **Классические Django Views (HTML)**
   - Рендерят шаблоны с помощью Jinja2.
   - Используют декоратор `@login_required` для защиты маршрутов.
   - Обрабатывают формы создания сообществ, проектов, событий.

2. **JSON API Endpoints**
   - Возвращают данные в формате JSON.
   - Используются для динамических компонентов интерфейса (AJAX).
   - `/api/tasks/...` — создание, обновление (Drag&Drop), удаление задач и комментариев.
   - `/api/communities/<id>/chat/...` — отправка и получение сообщений чата (Polling).

### 4.3. Фронтенд (`templates/` и CSS)

- **Дизайн**: Современный темный UI с использованием CSS Variables. Стили встроены в `base.html` для упрощения развертывания.
- **Канбан-доска**: Реализована на Vanilla JavaScript с использованием HTML5 Drag and Drop API.
- **Чат**: Реализован через AJAX polling (опрос сервера каждые 3 секунды).
- **Графики**: Используется библиотека Chart.js (подключается через CDN).
- **Иконки**: FontAwesome 6 (через CDN).

## 5. Расширение функционала

При добавлении новых функций следуйте текущей структуре:

1. Добавьте модель в `core/models.py`.
2. Создайте миграцию: `python manage.py makemigrations`.
3. Примените миграцию: `python manage.py migrate`.
4. Зарегистрируйте модель в `core/admin.py` для управления через админку Django.
5. Создайте view в `core/views.py` и добавьте маршрут в `core/urls.py`.
6. Создайте HTML шаблон в папке `templates/`.
