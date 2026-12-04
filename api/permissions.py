"""DRF permission helpers enforcing TaskFlow multi-tenant RBAC."""

from rest_framework.permissions import BasePermission, SAFE_METHODS

from organizations.models import Membership
from projects.services import (
    can_edit_project,
    can_manage_project_tasks,
    can_update_task_progress,
    get_membership_for_project,
)


class IsOrganizationMember(BasePermission):
    """Allow access only to active members of the organization; writes restricted to admins."""

    def has_object_permission(self, request, view, obj):
        membership = Membership.objects.filter(
            organization=obj,
            user=request.user,
            status=Membership.STATUS_ACTIVE,
        ).first()
        if not membership:
            return False
        if request.method in SAFE_METHODS:
            return True
        return membership.is_admin


class IsProjectAuthorized(BasePermission):
    """Allow safe reads to accessible project participants; mutations to authorized editors."""

    def has_object_permission(self, request, view, obj):
        if obj.organization_id is None:
            return obj.owner_id == request.user.id
        membership = get_membership_for_project(request.user, obj)
        if not membership:
            return False
        if request.method in SAFE_METHODS:
            if membership.is_admin or obj.owner_id == request.user.id:
                return True
            return (
                (obj.team_id and obj.team.team_lead_id == membership.id)
                or obj.project_members.filter(membership=membership).exists()
                or obj.tasks.filter(assigned_to=membership).exists()
            )
        return can_edit_project(request.user, obj, membership)


class IsTaskAuthorized(BasePermission):
    """Allow task reads to project participants, status updates to assignees, full edits to managers."""

    def has_object_permission(self, request, view, obj):
        project = obj.project
        if project.organization_id is None:
            return project.owner_id == request.user.id
        membership = get_membership_for_project(request.user, project)
        if not membership:
            return False
        if request.method in SAFE_METHODS:
            if membership.is_admin or project.owner_id == request.user.id:
                return True
            return (
                (project.team_id and project.team.team_lead_id == membership.id)
                or project.project_members.filter(membership=membership).exists()
                or obj.assigned_to_id == membership.id
            )
        if getattr(view, 'action', None) in {'update_status', 'comments'}:
            return can_update_task_progress(request.user, obj, membership)
        return can_manage_project_tasks(request.user, project, membership)
