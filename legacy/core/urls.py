from django.urls import path
from . import views

urlpatterns = [
    # Landing
    path('', views.landing, name='landing'),
    
    # Auth
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    
    # Dashboard
    path('dashboard/', views.dashboard, name='dashboard'),
    
    # Communities
    path('communities/', views.communities_list, name='communities_list'),
    path('communities/create/', views.community_create, name='community_create'),
    path('communities/<int:pk>/', views.community_detail, name='community_detail'),
    path('communities/<int:pk>/join/', views.community_join, name='community_join'),
    path('communities/<int:pk>/leave/', views.community_leave, name='community_leave'),
    
    # Projects
    path('communities/<int:community_pk>/projects/create/', views.project_create, name='project_create'),
    path('projects/<int:pk>/', views.project_detail, name='project_detail'),
    
    # Tasks API
    path('api/tasks/create/', views.task_create, name='task_create'),
    path('api/tasks/<int:pk>/', views.task_detail_api, name='task_detail_api'),
    path('api/tasks/<int:pk>/update/', views.task_update, name='task_update'),
    path('api/tasks/<int:pk>/delete/', views.task_delete, name='task_delete'),
    path('api/tasks/<int:task_pk>/comments/', views.comment_create, name='comment_create'),
    path('api/tasks/<int:task_pk>/chat/', views.task_chat_messages, name='task_chat_messages'),
    path('api/tasks/<int:task_pk>/chat/send/', views.task_chat_send, name='task_chat_send'),
    
    # Commits API
    path('api/commits/', views.commits_list, name='commits_list'),
    path('api/commits/graph/', views.commits_api, name='commits_api'),
    
    # Chat API
    path('api/communities/<int:community_pk>/chat/send/', views.chat_send, name='chat_send'),
    path('api/communities/<int:community_pk>/chat/messages/', views.chat_messages, name='chat_messages'),
    
    # Events
    path('events/', views.events_list, name='events_list'),
    path('events/create/', views.event_create, name='event_create'),
    
    # Community Settings
    path('community-settings/', views.community_settings, name='community_settings'),
    path('community/<int:pk>/remove-member/<int:member_id>/', views.community_remove_member, name='community_remove_member'),
    
    # Analytics
    path('analytics/', views.analytics, name='analytics'),
    
    # Activity Tree
    path('activity-tree/', views.activity_tree, name='activity_tree'),
    
    # Admin Panel
    path('admin-panel/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/users/', views.admin_users, name='admin_users'),
    path('admin-panel/users/<int:user_id>/toggle-block/', views.admin_user_toggle_block, name='admin_user_toggle_block'),
    path('admin-panel/communities/', views.admin_communities, name='admin_communities'),
    path('admin-panel/projects/', views.admin_projects, name='admin_projects'),
    path('admin-panel/tasks/', views.admin_tasks, name='admin_tasks'),
    path('admin-panel/commits/', views.admin_commits, name='admin_commits'),
    path('admin-panel/events/', views.admin_events, name='admin_events'),
    path('admin-panel/analytics/', views.admin_analytics, name='admin_analytics'),
]
