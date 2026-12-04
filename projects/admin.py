from django.contrib import admin

from .models import Project, ProjectMember


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'team', 'owner', 'status', 'updated_at')
    list_filter = ('status', 'organization', 'created_at')
    search_fields = ('name', 'description', 'owner__username', 'organization__name')


@admin.register(ProjectMember)
class ProjectMemberAdmin(admin.ModelAdmin):
    list_display = ('project', 'membership', 'role', 'added_at')
    list_filter = ('role', 'project__organization')
    search_fields = ('project__name', 'membership__user__username')
