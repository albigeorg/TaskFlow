"""Authorization and multi-tenant query helpers for Projects and Tasks."""

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404

from organizations.models import Membership
from .models import Project, ProjectMember


def get_membership_for_project(user, project: Project):
    """Return active organization membership for user on project's organization, or None."""
    if not user or not user.is_authenticated or not project.organization_id:
        return None
    return (
        Membership.objects.select_related('organization', 'user')
        .filter(
            user=user,
            organization_id=project.organization_id,
            status=Membership.STATUS_ACTIVE,
        )
        .first()
    )


def get_accessible_projects(user, active_membership=None, scope: str = 'auto'):
    """
    Return projects visible to `user` in the active workspace.

    - When `scope == 'personal'` or `active_membership is None`: personal projects owned by user.
    - When `active_membership` is set: strictly scoped to `active_membership.organization`
      according to the user's role (Admin -> all org projects; Team Lead / Employee ->
      owned, led-team, ProjectMember, or assigned-task projects).
    """
    if not user or not user.is_authenticated:
        return Project.objects.none()

    if scope == 'personal' or active_membership is None:
        return Project.objects.filter(owner=user, organization__isnull=True).select_related('owner')

    org = active_membership.organization
    base_qs = Project.objects.filter(organization=org).select_related(
        'owner', 'organization', 'team'
    )

    if active_membership.is_admin:
        return base_qs

    return base_qs.filter(
        Q(owner=user)
        | Q(team__team_lead=active_membership)
        | Q(project_members__membership=active_membership)
        | Q(tasks__assigned_to=active_membership)
    ).distinct()


def get_authorized_project_or_404(user, project_id):
    """
    Fetch a project by ID and enforce personal or multi-tenant membership access.
    Non-members always receive Http404 to avoid tenant/resource IDOR enumeration.
    Returns `(project, org_membership)`.
    """
    if not user or not user.is_authenticated:
        raise Http404('Project not found.')

    project = (
        Project.objects.select_related('owner', 'organization', 'team')
        .filter(pk=project_id)
        .first()
    )
    if not project:
        raise Http404('Project not found.')

    if project.organization_id is None:
        if project.owner_id != user.id:
            raise Http404('Project not found.')
        return project, None

    org_membership = get_membership_for_project(user, project)
    if not org_membership:
        raise Http404('Project not found.')

    if org_membership.is_admin or project.owner_id == user.id:
        return project, org_membership

    has_access = (
        (project.team_id and project.team.team_lead_id == org_membership.id)
        or ProjectMember.objects.filter(project=project, membership=org_membership).exists()
        or project.tasks.filter(assigned_to=org_membership).exists()
    )
    if not has_access:
        raise Http404('Project not found.')

    return project, org_membership


def can_create_org_project(org_membership) -> bool:
    """Only Company Admins and Team Leads may create organization projects."""
    if not org_membership or org_membership.status != Membership.STATUS_ACTIVE:
        return False
    return org_membership.role in {Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD}


def can_edit_project(user, project: Project, org_membership=None) -> bool:
    """Check whether the user can edit project metadata, delete project, or manage members."""
    if not user or not user.is_authenticated:
        return False
    if project.organization_id is None:
        return project.owner_id == user.id
    if not org_membership or org_membership.organization_id != project.organization_id:
        return False
    if org_membership.status != Membership.STATUS_ACTIVE:
        return False
    if org_membership.is_admin or project.owner_id == user.id:
        return True
    if project.team_id and project.team.team_lead_id == org_membership.id:
        return True
    return ProjectMember.objects.filter(
        project=project,
        membership=org_membership,
        role=ProjectMember.ROLE_MANAGER,
    ).exists()


def can_manage_project_tasks(user, project: Project, org_membership=None) -> bool:
    """Check whether the user can create, edit, delete, or assign tasks in `project`."""
    if can_edit_project(user, project, org_membership):
        return True
    if org_membership and org_membership.is_team_lead:
        return ProjectMember.objects.filter(project=project, membership=org_membership).exists()
    return False


def can_modify_task(user, task, org_membership=None) -> bool:
    """Check whether the user can edit, delete, or assign a task."""
    return can_manage_project_tasks(user, task.project, org_membership)


def can_update_task_progress(user, task, org_membership=None) -> bool:
    """
    Return True if user can update task status/priority or collaborate on the task.
    Assigned employees and contributors can update progress; viewers cannot mutate.
    """
    if can_manage_project_tasks(user, task.project, org_membership):
        return True
    if not org_membership or org_membership.organization_id != task.project.organization_id:
        return False
    if task.assigned_to_id == org_membership.id:
        return True
    return ProjectMember.objects.filter(
        project=task.project,
        membership=org_membership,
        role__in=[ProjectMember.ROLE_MANAGER, ProjectMember.ROLE_CONTRIBUTOR],
    ).exists()


def require_project_edit_permission(user, project: Project, org_membership=None) -> None:
    if not can_edit_project(user, project, org_membership):
        raise PermissionDenied('You do not have permission to modify this project.')
