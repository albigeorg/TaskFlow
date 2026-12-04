from django.contrib import admin

from .models import Notification, Task, TaskActivity, TaskAttachment, TaskComment


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'assigned_to', 'status', 'priority', 'due_date', 'created_at')
    list_filter = ('status', 'priority', 'due_date', 'project')
    search_fields = ('title', 'description', 'project__name', 'assigned_to__user__username')


@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ('task', 'author', 'is_deleted', 'created_at')
    list_filter = ('is_deleted', 'created_at')
    search_fields = ('body', 'task__title', 'author__username')


@admin.register(TaskActivity)
class TaskActivityAdmin(admin.ModelAdmin):
    list_display = ('task', 'actor', 'action', 'created_at')
    list_filter = ('action', 'created_at')
    search_fields = ('description', 'task__title', 'actor__username')


@admin.register(TaskAttachment)
class TaskAttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'task', 'uploaded_by', 'file_size', 'created_at')
    search_fields = ('original_name', 'task__title', 'uploaded_by__username')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'verb', 'organization', 'is_read', 'created_at')
    list_filter = ('is_read', 'verb', 'organization')
    search_fields = ('message', 'recipient__username')
