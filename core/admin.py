from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Community, Project, Task, TaskComment, ChatMessage, Event, TaskChatMessage, Commit

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ['username', 'email', 'date_joined', 'is_staff']

@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner', 'created_at']
    filter_horizontal = ['members']

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'community', 'created_at']

@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ['title', 'project', 'assignee', 'priority', 'status', 'created_at']
    list_filter = ['status', 'priority']

@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ['task', 'author', 'created_at']

@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ['community', 'sender', 'created_at']

@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ['title', 'community', 'date_time', 'location']


@admin.register(TaskChatMessage)
class TaskChatMessageAdmin(admin.ModelAdmin):
    list_display = ['task', 'sender', 'text', 'created_at']


@admin.register(Commit)
class CommitAdmin(admin.ModelAdmin):
    list_display = ['user', 'action', 'target_name', 'created_at']
    list_filter = ['action', 'created_at']
