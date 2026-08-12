from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db.models import Count, Q
import json
from datetime import datetime

from .models import User, Community, CommunityRole, Project, Task, TaskComment, ChatMessage, Event, TaskChatMessage, Commit


def landing(request):
    """Лендинг-страница для неавторизованных пользователей"""
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'landing.html')


def register_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        if User.objects.filter(username=username).exists():
            return render(request, 'auth/register.html', {'error': 'Пользователь с таким именем уже существует'})
        user = User.objects.create_user(username=username, email=email, password=password)
        login(request, user)
        return redirect('dashboard')
    return render(request, 'auth/register.html')


def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('dashboard')
        else:
            return render(request, 'auth/login.html', {'error': 'Неверный логин или пароль'})
    return render(request, 'auth/login.html')


def logout_view(request):
    logout(request)
    return redirect('landing')


@login_required
def dashboard(request):
    user = request.user
    communities = user.communities.all()
    my_tasks = Task.objects.filter(assignee=user).exclude(status='done')[:5]
    upcoming_events = Event.objects.filter(
        community__in=communities, date_time__gte=timezone.now()
    ).order_by('date_time')[:5]
    total_tasks = Task.objects.filter(assignee=user).count()
    done_tasks = Task.objects.filter(assignee=user, status='done').count()
    context = {
        'communities': communities,
        'my_tasks': my_tasks,
        'upcoming_events': upcoming_events,
        'total_tasks': total_tasks,
        'done_tasks': done_tasks,
        'communities_count': communities.count(),
        'is_admin': _is_admin(user),
    }
    return render(request, 'dashboard.html', context)


@login_required
def communities_list(request):
    user = request.user
    my_communities = user.communities.all()
    all_communities = Community.objects.exclude(members=user)
    return render(request, 'communities/list.html', {
        'my_communities': my_communities,
        'all_communities': all_communities,
    })


@login_required
def community_create(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        community = Community.objects.create(name=name, description=description, owner=request.user)
        community.members.add(request.user)
        create_commit(request.user, 'community_created', 'community', community.id, community.name, community=community)
        return redirect('community_detail', pk=community.pk)
    return render(request, 'communities/create.html')


@login_required
def community_detail(request, pk):
    community = get_object_or_404(Community, pk=pk)
    is_member = request.user in community.members.all()
    projects = community.projects.all()
    events = community.events.filter(date_time__gte=timezone.now()).order_by('date_time')[:5]
    messages = list(reversed(list(community.messages.order_by('-created_at')[:50])))
    return render(request, 'communities/detail.html', {
        'community': community,
        'is_member': is_member,
        'projects': projects,
        'events': events,
        'messages': messages,
    })


@login_required
def community_join(request, pk):
    community = get_object_or_404(Community, pk=pk)
    community.members.add(request.user)
    create_commit(request.user, 'community_joined', 'community', community.id, community.name, community=community)
    return redirect('community_detail', pk=pk)


@login_required
def community_leave(request, pk):
    community = get_object_or_404(Community, pk=pk)
    community.members.remove(request.user)
    create_commit(request.user, 'community_left', 'community', community.id, community.name, community=community)
    return redirect('communities_list')


@login_required
def project_create(request, community_pk):
    community = get_object_or_404(Community, pk=community_pk)
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        project = Project.objects.create(name=name, description=description, community=community)
        create_commit(request.user, 'project_created', 'project', project.id, project.name, community=community)
        return redirect('project_detail', pk=project.pk)
    return render(request, 'projects/create.html', {'community': community})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    tasks_todo = project.tasks.filter(status='todo')
    tasks_in_progress = project.tasks.filter(status='in_progress')
    tasks_done = project.tasks.filter(status='done')
    members = project.community.members.all()
    return render(request, 'projects/detail.html', {
        'project': project,
        'tasks_todo': tasks_todo,
        'tasks_in_progress': tasks_in_progress,
        'tasks_done': tasks_done,
        'members': members,
    })


@login_required
@csrf_exempt
def task_create(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        project = get_object_or_404(Project, pk=data.get('project_id'))
        assignee = None
        if data.get('assignee_id'):
            assignee = get_object_or_404(User, pk=data['assignee_id'])
        task = Task.objects.create(
            title=data.get('title'),
            description=data.get('description', ''),
            project=project,
            assignee=assignee,
            priority=data.get('priority', 'medium'),
            status=data.get('status', 'todo'),
        )
        create_commit(request.user, 'task_created', 'task', task.id, task.title, community=project.community)
        return JsonResponse({
            'id': task.id, 'title': task.title, 'description': task.description,
            'priority': task.priority, 'status': task.status,
            'assignee': task.assignee.username if task.assignee else None,
            'assignee_id': task.assignee.id if task.assignee else None,
        })
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
@csrf_exempt
def task_update(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if request.method in ['PUT', 'PATCH', 'POST']:
        data = json.loads(request.body)
        if 'title' in data: task.title = data['title']
        if 'description' in data: task.description = data['description']
        if 'status' in data: task.status = data['status']
        if 'priority' in data: task.priority = data['priority']
        if 'assignee_id' in data:
            task.assignee = get_object_or_404(User, pk=data['assignee_id']) if data['assignee_id'] else None
        task.save()
        if 'status' in data:
            create_commit(request.user, 'task_status_changed', 'task', task.id, task.title, f'Статус: {data["status"]}', community=task.project.community)
        else:
            create_commit(request.user, 'task_updated', 'task', task.id, task.title, community=task.project.community)
        return JsonResponse({
            'id': task.id, 'title': task.title, 'description': task.description,
            'priority': task.priority, 'status': task.status,
            'assignee': task.assignee.username if task.assignee else None,
            'assignee_id': task.assignee.id if task.assignee else None,
        })
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
@csrf_exempt
def task_delete(request, pk):
    task = get_object_or_404(Task, pk=pk)
    if request.method in ['DELETE', 'POST']:
        task_name = task.title
        task_community = task.project.community
        task.delete()
        create_commit(request.user, 'task_deleted', 'task', None, task_name, community=task_community)
        return JsonResponse({'success': True})
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
def task_detail_api(request, pk):
    task = get_object_or_404(Task, pk=pk)
    comments = []
    for c in task.comments.select_related('author').order_by('created_at'):
        comments.append({
            'id': c.id, 'text': c.text,
            'author': c.author.username,
            'created_at': c.created_at.strftime('%d.%m.%Y %H:%M'),
        })
    return JsonResponse({
        'id': task.id, 'title': task.title, 'description': task.description,
        'priority': task.priority, 'status': task.status,
        'assignee': task.assignee.username if task.assignee else None,
        'assignee_id': task.assignee.id if task.assignee else None,
        'comments': comments,
    })


@login_required
@csrf_exempt
def comment_create(request, task_pk):
    task = get_object_or_404(Task, pk=task_pk)
    if request.method == 'POST':
        data = json.loads(request.body)
        comment = TaskComment.objects.create(task=task, author=request.user, text=data.get('text'))
        create_commit(request.user, 'task_commented', 'task', task.id, task.title, f'Комментарий: {data.get("text", "")[:50]}', community=task.project.community)
        return JsonResponse({
            'id': comment.id, 'text': comment.text,
            'author': comment.author.username,
            'created_at': comment.created_at.strftime('%d.%m.%Y %H:%M'),
        })
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
@csrf_exempt
def chat_send(request, community_pk):
    community = get_object_or_404(Community, pk=community_pk)
    if request.method == 'POST':
        text = request.POST.get('text', '')
        attachment = request.FILES.get('attachment')
        msg = ChatMessage.objects.create(community=community, sender=request.user, text=text, attachment=attachment)
        return JsonResponse({
            'id': msg.id, 'text': msg.text, 'sender': msg.sender.username,
            'created_at': msg.created_at.strftime('%d.%m.%Y %H:%M'),
            'attachment': msg.attachment.url if msg.attachment else None,
        })
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
def chat_messages(request, community_pk):
    community = get_object_or_404(Community, pk=community_pk)
    since_id = request.GET.get('since_id', 0)
    messages = ChatMessage.objects.filter(
        community=community, id__gt=since_id
    ).select_related('sender').order_by('created_at')[:50]
    data = [{
        'id': m.id, 'text': m.text, 'sender': m.sender.username,
        'created_at': m.created_at.strftime('%d.%m.%Y %H:%M'),
        'attachment': m.attachment.url if m.attachment else None,
        'is_mine': m.sender == request.user,
    } for m in messages]
    return JsonResponse({'messages': data})


@login_required
def events_list(request):
    user = request.user
    communities = user.communities.all()
    events = Event.objects.filter(community__in=communities).order_by('date_time')
    return render(request, 'events/list.html', {'events': events})


@login_required
def event_create(request):
    user = request.user
    communities = user.communities.all()
    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description')
        community_id = request.POST.get('community_id')
        date_time_str = request.POST.get('date_time')
        location = request.POST.get('location', '')
        community = get_object_or_404(Community, pk=community_id)
        date_time = datetime.strptime(date_time_str, '%Y-%m-%dT%H:%M')
        event = Event.objects.create(title=title, description=description, community=community, date_time=date_time, location=location)
        create_commit(request.user, 'event_created', 'event', event.id, event.title, community=community)
        return redirect('events_list')
    return render(request, 'events/create.html', {'communities': communities})


def create_commit(user, action, target_type=None, target_id=None, target_name=None, details=None, community=None):
    """Создать запись коммита с формированием цепочки (parent -> last commit для этого target)"""
    # Находим последний коммит для этого же target
    last_commit = None
    if target_type and target_id:
        last_commit = Commit.objects.filter(
            target_type=target_type, target_id=target_id
        ).order_by('-created_at').first()
    
    commit = Commit(
        id=__import__('uuid').uuid4().hex[:16],
        user=user, action=action, target_type=target_type,
        target_id=target_id, target_name=target_name,
        details=details, community=community,
        parent=last_commit,
    )
    commit.save()
    return commit


@login_required
@csrf_exempt
def task_chat_send(request, task_pk):
    """Отправить сообщение в чат задачи"""
    task = get_object_or_404(Task, pk=task_pk)
    if request.method == 'POST':
        data = json.loads(request.body)
        text = data.get('text', '')
        if not text:
            return JsonResponse({'error': 'Пустое сообщение'}, status=400)
        msg = TaskChatMessage.objects.create(task=task, sender=request.user, text=text)
        create_commit(request.user, 'chat_message', 'task', task.id, task.title, f'Сообщение в чате задачи', community=task.project.community)
        return JsonResponse({
            'id': msg.id, 'text': msg.text, 'sender': msg.sender.username,
            'created_at': msg.created_at.strftime('%d.%m.%Y %H:%M'),
        })
    return JsonResponse({'error': 'Method not allowed'}, status=405)


@login_required
def task_chat_messages(request, task_pk):
    """Получить сообщения чата задачи"""
    task = get_object_or_404(Task, pk=task_pk)
    since_id = request.GET.get('since_id', 0)
    messages = TaskChatMessage.objects.filter(
        task=task, id__gt=since_id
    ).select_related('sender').order_by('created_at')[:100]
    data = [{
        'id': m.id, 'text': m.text, 'sender': m.sender.username,
        'created_at': m.created_at.strftime('%d.%m.%Y %H:%M'),
        'is_mine': m.sender == request.user,
    } for m in messages]
    return JsonResponse({'messages': data})


@login_required
def commits_list(request):
    """Список коммитов для Activity Tree"""
    user = request.user
    communities = user.communities.all()
    commits = Commit.objects.filter(community__in=communities).select_related('user')[:100]
    data = [{
        'id': c.id, 'user': c.user.username, 'action': c.get_action_display(),
        'action_key': c.action, 'target_type': c.target_type,
        'target_id': c.target_id, 'target_name': c.target_name,
        'details': c.details, 'created_at': c.created_at.strftime('%d.%m.%Y %H:%M'),
    } for c in commits]
    return JsonResponse({'commits': data})


@login_required
def commits_api(request):
    """API для получения коммитов (для графа)"""
    user = request.user
    communities = user.communities.all()
    commits = Commit.objects.filter(community__in=communities).select_related('user', 'community')[:200]
    
    nodes = []
    edges = []
    seen_users = set()
    seen_targets = set()
    
    for c in commits:
        # Node for user
        if c.user.username not in seen_users:
            nodes.append({'id': f'user_{c.user.username}', 'label': c.user.username, 'type': 'user'})
            seen_users.add(c.user.username)
        
        # Node for target
        if c.target_type and c.target_id:
            target_key = f'{c.target_type}_{c.target_id}'
            if target_key not in seen_targets:
                nodes.append({'id': target_key, 'label': c.target_name or c.target_type, 'type': c.target_type})
                seen_targets.add(target_key)
            edges.append({
                'from': f'user_{c.user.username}', 'to': target_key,
                'label': c.get_action_display(), 'date': c.created_at.strftime('%d.%m.%Y %H:%M'),
            })
    
    return JsonResponse({'nodes': nodes, 'edges': edges})


@login_required
def community_settings(request):
    """Управление сообществом: участники, роли"""
    user = request.user
    # Берём первое сообщество, где пользователь владелец
    owned = user.owned_communities.all()
    if owned.exists():
        community = owned.first()
    else:
        community = user.communities.first()
    if not community:
        return render(request, 'communities/settings.html', {'community': None, 'members': [], 'is_owner': False})
    
    is_owner = (community.owner == user)
    members = community.members.all()
    return render(request, 'communities/settings.html', {
        'community': community,
        'members': members,
        'is_owner': is_owner,
    })


@login_required
@csrf_exempt
def community_remove_member(request, pk, member_id):
    """Удаление участника из сообщества (только владелец)"""
    community = get_object_or_404(Community, pk=pk)
    if community.owner != request.user:
        return JsonResponse({'error': 'Нет прав'}, status=403)
    member = get_object_or_404(User, pk=member_id)
    community.members.remove(member)
    create_commit(request.user, 'member_removed', 'community', community.id, community.name, f'Удалён: {member.username}', community=community)
    return JsonResponse({'success': True})


@login_required
def analytics(request):
    user = request.user
    communities = user.communities.all()
    tasks_by_status = {
        'todo': Task.objects.filter(project__community__in=communities, status='todo').count(),
        'in_progress': Task.objects.filter(project__community__in=communities, status='in_progress').count(),
        'done': Task.objects.filter(project__community__in=communities, status='done').count(),
    }
    tasks_by_priority = {
        'high': Task.objects.filter(project__community__in=communities, priority='high').count(),
        'medium': Task.objects.filter(project__community__in=communities, priority='medium').count(),
        'low': Task.objects.filter(project__community__in=communities, priority='low').count(),
    }
    top_contributors = User.objects.filter(
        communities__in=communities
    ).annotate(tasks_done=Count('assigned_tasks', filter=Q(assigned_tasks__status='done'))).order_by('-tasks_done')[:5]
    projects_data = [{'name': c.name, 'projects': c.projects.count(), 'members': c.members.count()} for c in communities]
    context = {
        'tasks_by_status': tasks_by_status,
        'tasks_by_priority': tasks_by_priority,
        'top_contributors': top_contributors,
        'projects_data': json.dumps(projects_data),
        'total_tasks': sum(tasks_by_status.values()),
        'total_members': sum(c.members.count() for c in communities),
        'total_projects': sum(c.projects.count() for c in communities),
    }
    return render(request, 'analytics.html', context)


@login_required
def activity_tree(request):
    user = request.user
    communities = user.communities.all()
    
    # Получаем параметры фильтров
    level = request.GET.get('level', 'full')
    status_filter = request.GET.get('status', 'all')
    period = request.GET.get('period', 'all')
    assignee_filter = request.GET.get('assignee', 'all')
    priority_filter = request.GET.get('priority', 'all')
    search = request.GET.get('search', '')
    
    # Базовый queryset проектов
    projects_qs = Project.objects.filter(community__in=communities).prefetch_related('ideas__branches__tasks')
    
    # Фильтр по уровню детализации
    if level == 'projects':
        projects_qs = projects_qs.prefetch_related('ideas')
    elif level == 'ideas':
        projects_qs = projects_qs.prefetch_related('ideas__branches')
    
    projects = projects_qs.all()
    tree_data = []
    for project in projects:
        ideas_data = []
        for idea in project.ideas.all().prefetch_related('branches__tasks'):
            # Фильтр по статусу
            if status_filter != 'all' and idea.status != status_filter:
                continue
            branches_data = []
            for branch in idea.branches.all().prefetch_related('tasks'):
                # Фильтр по статусу ветки
                if status_filter != 'all' and branch.status != status_filter:
                    continue
                tasks_qs = branch.tasks.all()
                # Фильтр по приоритету
                if priority_filter != 'all':
                    tasks_qs = tasks_qs.filter(priority=priority_filter)
                # Фильтр по исполнителю
                if assignee_filter == 'me':
                    tasks_qs = tasks_qs.filter(assignee=user)
                tasks_data = [{'id': t.id, 'title': t.title, 'status': t.status, 'priority': t.priority} for t in tasks_qs]
                if tasks_data or level != 'full':
                    branches_data.append({'id': branch.id, 'title': branch.title, 'status': branch.status, 'tasks': tasks_data})
            if branches_data or level not in ['branches', 'full']:
                ideas_data.append({'id': idea.id, 'title': idea.title, 'status': idea.status, 'branches': branches_data})
        if ideas_data or level != 'full':
            tree_data.append({'id': project.id, 'name': project.name, 'community': project.community.name, 'ideas': ideas_data})
    
    # Данные для графа
    commits_qs = Commit.objects.filter(community__in=communities).select_related('user', 'community', 'parent')
    
    # Фильтр по периоду
    from datetime import datetime, timedelta
    if period == 'week':
        commits_qs = commits_qs.filter(created_at__gte=datetime.now() - timedelta(days=7))
    elif period == 'month':
        commits_qs = commits_qs.filter(created_at__gte=datetime.now() - timedelta(days=30))
    elif period == 'year':
        commits_qs = commits_qs.filter(created_at__gte=datetime.now() - timedelta(days=365))
    
    # Фильтр по исполнителю
    if assignee_filter == 'me':
        commits_qs = commits_qs.filter(user=user)
    
    commits = commits_qs[:200]
    
    # Строим граф
    nodes = []
    edges = []
    seen = set()
    
    def add_node(id, label, type_):
        if id not in seen:
            nodes.append({'id': id, 'label': label, 'type': type_})
            seen.add(id)
    
    for c in commits:
        user_key = f'user_{c.user.username}'
        add_node(user_key, c.user.username, 'user')
        
        if c.target_type == 'community' and c.target_id:
            key = f'community_{c.target_id}'
            add_node(key, c.target_name or 'Сообщество', 'community')
            edges.append({'from': user_key, 'to': key, 'label': c.get_action_display()})
        
        if c.target_type == 'project' and c.target_id:
            key = f'project_{c.target_id}'
            add_node(key, c.target_name or 'Проект', 'project')
            if c.community:
                comm_key = f'community_{c.community.id}'
                add_node(comm_key, c.community.name, 'community')
                edges.append({'from': comm_key, 'to': key, 'label': ''})
            edges.append({'from': user_key, 'to': key, 'label': c.get_action_display()})
        
        if c.target_type == 'idea' and c.target_id:
            key = f'idea_{c.target_id}'
            add_node(key, c.target_name or 'Идея', 'idea')
            edges.append({'from': user_key, 'to': key, 'label': c.get_action_display()})
        
        if c.target_type == 'branch' and c.target_id:
            key = f'branch_{c.target_id}'
            add_node(key, c.target_name or 'Ветка', 'branch')
            edges.append({'from': user_key, 'to': key, 'label': c.get_action_display()})
        
        if c.target_type == 'task' and c.target_id:
            key = f'task_{c.target_id}'
            add_node(key, c.target_name or 'Задача', 'task')
            edges.append({'from': user_key, 'to': key, 'label': c.get_action_display()})
            
            if c.parent:
                parent_key = f'commit_{c.parent.id}'
                add_node(parent_key, c.parent.get_action_display(), 'commit')
                edges.append({'from': parent_key, 'to': f'commit_{c.id}', 'label': ''})
            else:
                commit_key = f'commit_{c.id}'
                add_node(commit_key, c.get_action_display(), 'commit')
                edges.append({'from': key, 'to': commit_key, 'label': ''})
    
    # Список коммитов
    commits_list = []
    for c in commits:
        commits_list.append({
            'id': c.id, 'user': c.user.username, 'action': c.get_action_display(),
            'action_key': c.action, 'target_type': c.target_type,
            'target_id': c.target_id, 'target_name': c.target_name,
            'details': c.details, 'created_at': c.created_at.strftime('%d.%m.%Y %H:%M'),
            'parent_id': c.parent_id,
        })
    
    return render(request, 'activity_tree.html', {
        'tree_data': json.dumps(tree_data),
        'projects': projects,
        'graph_nodes': json.dumps(nodes),
        'graph_edges': json.dumps(edges),
        'commits': commits_list,
    })


# ==================== АДМИН-ПАНЕЛЬ ====================

def _is_admin(user):
    """Проверка: является ли пользователь админом хотя бы одного сообщества"""
    return CommunityRole.objects.filter(user=user, role__in=['owner', 'admin']).exists()


def admin_required(view_func):
    """Декоратор: только для админов сообществ"""
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not _is_admin(request.user):
            return render(request, 'errors/403.html', status=403)
        return view_func(request, *args, **kwargs)
    return wrapper


@login_required
@admin_required
def admin_dashboard(request):
    """Главная админ-панель"""
    user = request.user
    # Сообщества, где пользователь админ/владелец
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    total_members = User.objects.filter(communities__in=admin_communities).distinct().count()
    total_projects = Project.objects.filter(community__in=admin_communities).count()
    total_tasks = Task.objects.filter(project__community__in=admin_communities).count()
    total_commits = Commit.objects.filter(community__in=admin_communities).count()
    
    # Последние коммиты
    recent_commits = Commit.objects.filter(community__in=admin_communities).select_related('user')[:20]
    
    # Активные задачи
    active_tasks = Task.objects.filter(
        project__community__in=admin_communities, status__in=['todo', 'in_progress']
    ).select_related('assignee', 'project')[:20]
    
    context = {
        'admin_communities': admin_communities,
        'total_members': total_members,
        'total_projects': total_projects,
        'total_tasks': total_tasks,
        'total_commits': total_commits,
        'recent_commits': recent_commits,
        'active_tasks': active_tasks,
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
@admin_required
def admin_users(request):
    """Управление пользователями"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    # Пользователи из админских сообществ
    users = User.objects.filter(communities__in=admin_communities).distinct().order_by('username')
    
    # Фильтры
    search = request.GET.get('search', '')
    if search:
        users = users.filter(username__icontains=search)
    
    context = {'users': users, 'search': search}
    return render(request, 'admin/users.html', context)


@login_required
@admin_required
def admin_user_toggle_block(request, user_id):
    """Блокировка/разблокировка пользователя"""
    target_user = get_object_or_404(User, pk=user_id)
    if target_user == request.user:
        return JsonResponse({'error': 'Нельзя блокировать себя'}, status=400)
    
    target_user.is_blocked = not target_user.is_blocked
    target_user.save()
    
    action = 'заблокирован' if target_user.is_blocked else 'разблокирован'
    return JsonResponse({'success': True, 'message': f'Пользователь {action}', 'is_blocked': target_user.is_blocked})


@login_required
@admin_required
def admin_communities(request):
    """Управление сообществами"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    context = {'communities': admin_communities}
    return render(request, 'admin/communities.html', context)


@login_required
@admin_required
def admin_projects(request):
    """Управление проектами"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    projects = Project.objects.filter(community__in=admin_communities).select_related('community').order_by('-created_at')
    
    context = {'projects': projects}
    return render(request, 'admin/projects.html', context)


@login_required
@admin_required
def admin_tasks(request):
    """Управление задачами"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    tasks = Task.objects.filter(project__community__in=admin_communities).select_related(
        'assignee', 'project', 'branch'
    ).order_by('-created_at')
    
    # Фильтры
    status = request.GET.get('status', '')
    priority = request.GET.get('priority', '')
    if status:
        tasks = tasks.filter(status=status)
    if priority:
        tasks = tasks.filter(priority=priority)
    
    context = {'tasks': tasks, 'status': status, 'priority': priority}
    return render(request, 'admin/tasks.html', context)


@login_required
@admin_required
def admin_commits(request):
    """Просмотр всех коммитов"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    commits = Commit.objects.filter(community__in=admin_communities).select_related('user', 'community')[:200]
    
    context = {'commits': commits}
    return render(request, 'admin/commits.html', context)


@login_required
@admin_required
def admin_events(request):
    """Управление событиями"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    events = Event.objects.filter(community__in=admin_communities).order_by('-date_time')
    
    context = {'events': events}
    return render(request, 'admin/events.html', context)


@login_required
@admin_required
def admin_analytics(request):
    """Аналитика для админов"""
    user = request.user
    admin_communities = Community.objects.filter(
        Q(owner=user) | Q(roles__user=user, roles__role__in=['owner', 'admin'])
    ).distinct()
    
    # Статистика
    total_members = User.objects.filter(communities__in=admin_communities).distinct().count()
    total_projects = Project.objects.filter(community__in=admin_communities).count()
    total_tasks = Task.objects.filter(project__community__in=admin_communities).count()
    total_commits = Commit.objects.filter(community__in=admin_communities).count()
    
    tasks_by_status = {
        'todo': Task.objects.filter(project__community__in=admin_communities, status='todo').count(),
        'in_progress': Task.objects.filter(project__community__in=admin_communities, status='in_progress').count(),
        'done': Task.objects.filter(project__community__in=admin_communities, status='done').count(),
    }
    
    # Топ contributors
    top_contributors = User.objects.filter(
        communities__in=admin_communities
    ).annotate(
        tasks_done=Count('assigned_tasks', filter=Q(assigned_tasks__status='done')),
        commits_count=Count('commits', filter=Q(commits__community__in=admin_communities))
    ).order_by('-tasks_done', '-commits_count')[:10]
    
    context = {
        'total_members': total_members,
        'total_projects': total_projects,
        'total_tasks': total_tasks,
        'total_commits': total_commits,
        'tasks_by_status': tasks_by_status,
        'top_contributors': top_contributors,
    }
    return render(request, 'admin/analytics.html', context)
