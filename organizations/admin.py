from django.contrib import admin

from .models import Membership, Organization, OrganizationInvitation, Team, TeamMember


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_by', 'created_at')
    search_fields = ('name', 'slug', 'description')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'organization', 'role', 'status', 'joined_at')
    list_filter = ('role', 'status', 'organization')
    search_fields = ('user__username', 'user__email', 'organization__name')


@admin.register(OrganizationInvitation)
class OrganizationInvitationAdmin(admin.ModelAdmin):
    list_display = ('email', 'organization', 'role', 'status', 'invited_by', 'expires_at')
    list_filter = ('status', 'role', 'organization')
    search_fields = ('email', 'organization__name')


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'team_lead', 'created_at')
    list_filter = ('organization',)
    search_fields = ('name', 'organization__name', 'team_lead__user__username')


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ('team', 'membership', 'joined_at')
    list_filter = ('team__organization', 'team')
    search_fields = ('team__name', 'membership__user__username')
