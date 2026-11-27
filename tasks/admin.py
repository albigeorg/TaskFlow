from django.contrib import admin

from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'status', 'priority', 'due_date', 'updated_at')
    list_filter = ('status', 'priority', 'due_date')
    search_fields = ('title', 'description', 'project__name')
