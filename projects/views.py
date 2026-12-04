from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from organizations.models import Membership
from organizations.services import get_current_membership
from tasks.models import Task
from .forms import AddProjectMemberForm, ProjectForm
from .models import Project, ProjectMember
from .services import (
    can_create_org_project,
    can_edit_project,
    can_manage_project_tasks,
    get_accessible_projects,
    get_authorized_project_or_404,
)


@login_required
def dashboard_view(request):
    """Render the SaaS dashboard scoped to the active organization or personal workspace."""
    today = timezone.localdate()
    upcoming_limit = today + timedelta(days=7)

    active_membership = get_current_membership(request)
    user_projects = get_accessible_projects(request.user, active_membership)

    if active_membership:
        user_tasks = Task.objects.filter(project__in=user_projects).select_related(
            'project', 'assigned_to__user'
        )
        if active_membership.role == Membership.ROLE_EMPLOYEE:
            my_assigned_count = user_tasks.filter(assigned_to=active_membership).exclude(
                status=Task.STATUS_COMPLETED
            ).count()
        else:
            my_assigned_count = user_tasks.filter(assigned_to=active_membership).exclude(
                status=Task.STATUS_COMPLETED
            ).count()
    else:
        user_tasks = Task.objects.filter(
            project__owner=request.user, project__organization__isnull=True
        ).select_related('project')
        my_assigned_count = 0

    task_stats = user_tasks.aggregate(
        total_tasks=Count('id', distinct=True),
        pending_tasks=Count('id', filter=Q(status=Task.STATUS_PENDING), distinct=True),
        in_progress_tasks=Count('id', filter=Q(status=Task.STATUS_IN_PROGRESS), distinct=True),
        completed_tasks=Count('id', filter=Q(status=Task.STATUS_COMPLETED), distinct=True),
        overdue_tasks=Count(
            'id',
            filter=Q(due_date__lt=today) & ~Q(status=Task.STATUS_COMPLETED),
            distinct=True,
        ),
    )

    total_projects = user_projects.count()
    total_tasks = task_stats['total_tasks'] or 0
    completed_tasks = task_stats['completed_tasks'] or 0
    completion_rate = round((completed_tasks / total_tasks) * 100) if total_tasks else 0

    recent_projects = (
        user_projects.annotate(
            total_task_count=Count('tasks', distinct=True),
            completed_task_count=Count(
                'tasks', filter=Q(tasks__status=Task.STATUS_COMPLETED), distinct=True
            ),
        )
        .order_by('-updated_at')[:5]
    )

    recent_tasks = user_tasks.order_by('-created_at')[:5]

    upcoming_deadlines = (
        user_tasks.filter(due_date__gte=today, due_date__lte=upcoming_limit)
        .exclude(status=Task.STATUS_COMPLETED)
        .order_by('due_date', '-created_at')[:6]
    )

    overdue_task_list = (
        user_tasks.filter(due_date__lt=today)
        .exclude(status=Task.STATUS_COMPLETED)
        .order_by('due_date', '-created_at')[:6]
    )

    can_create_project_flag = (
        can_create_org_project(active_membership) if active_membership else True
    )

    context = {
        'total_projects': total_projects,
        'total_tasks': total_tasks,
        'pending_tasks': task_stats['pending_tasks'] or 0,
        'in_progress_tasks': task_stats['in_progress_tasks'] or 0,
        'completed_tasks': completed_tasks,
        'overdue_tasks': task_stats['overdue_tasks'] or 0,
        'completion_rate': completion_rate,
        'recent_projects': recent_projects,
        'recent_tasks': recent_tasks,
        'upcoming_deadlines': upcoming_deadlines,
        'overdue_task_list': overdue_task_list,
        'my_assigned_count': my_assigned_count,
        'can_create_project': can_create_project_flag,
    }
    return render(request, 'projects/dashboard.html', context)


@login_required
def create_project(request):
    """Create a project inside the active organization (Admin/Team Lead) or personal workspace."""
    active_membership = get_current_membership(request)
    scope = (request.GET.get('scope') or '').strip()

    if active_membership and scope != 'personal':
        if not can_create_org_project(active_membership):
            raise PermissionDenied('Only Company Admins and Team Leads can create organization projects.')
        organization = active_membership.organization
    else:
        organization = None

    if request.method == 'POST':
        form = ProjectForm(request.POST, organization=organization)
        if form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.owner = request.user
                project.organization = organization
                project.save()
                if organization and active_membership:
                    ProjectMember.objects.get_or_create(
                        project=project,
                        membership=active_membership,
                        defaults={'role': ProjectMember.ROLE_MANAGER},
                    )
            messages.success(request, f'Project "{project.name}" created successfully.')
            return redirect('project_list')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = ProjectForm(organization=organization)

    return render(
        request,
        'projects/create_project.html',
        {'form': form, 'target_organization': organization},
    )


@login_required
def project_list(request):
    """List authorized projects in the active organization or personal workspace."""
    active_membership = get_current_membership(request)
    scope = (request.GET.get('scope') or 'auto').strip()
    if scope not in {'auto', 'personal'}:
        scope = 'auto'

    projects = (
        get_accessible_projects(request.user, active_membership, scope=scope)
        .annotate(
            task_count=Count('tasks', distinct=True),
            completed_count=Count(
                'tasks', filter=Q(tasks__status=Task.STATUS_COMPLETED), distinct=True
            ),
        )
        .order_by('-updated_at')
    )

    personal_project_count = 0
    if active_membership:
        personal_project_count = Project.objects.filter(
            owner=request.user, organization__isnull=True
        ).count()

    can_create_project_flag = (
        True if (scope == 'personal' or not active_membership) else can_create_org_project(active_membership)
    )

    return render(
        request,
        'projects/project_list.html',
        {
            'projects': projects,
            'scope': scope,
            'personal_project_count': personal_project_count,
            'can_create_project': can_create_project_flag,
        },
    )


@login_required
def project_detail(request, project_id):
    """Show details, progress, members, and recent tasks for an authorized project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    today = timezone.localdate()

    summary = project.tasks.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status=Task.STATUS_PENDING)),
        in_progress=Count('id', filter=Q(status=Task.STATUS_IN_PROGRESS)),
        completed=Count('id', filter=Q(status=Task.STATUS_COMPLETED)),
        overdue=Count('id', filter=Q(due_date__lt=today) & ~Q(status=Task.STATUS_COMPLETED)),
    )
    total = summary['total'] or 0
    completed = summary['completed'] or 0
    progress_pct = round((completed / total) * 100) if total else 0

    tasks_qs = project.tasks.select_related('assigned_to__user').order_by('-created_at')[:6]

    can_edit = can_edit_project(request.user, project, org_membership)
    can_manage_tasks = can_manage_project_tasks(request.user, project, org_membership)

    project_members = (
        project.project_members.select_related('membership__user')
        .order_by('role', 'membership__user__username')
        if project.organization_id
        else ProjectMember.objects.none()
    )
    add_member_form = (
        AddProjectMemberForm(project=project)
        if project.organization_id and can_edit
        else None
    )

    return render(
        request,
        'projects/project_detail.html',
        {
            'project': project,
            'project_tasks': tasks_qs,
            'summary': summary,
            'progress_pct': progress_pct,
            'can_edit': can_edit,
            'can_manage_tasks': can_manage_tasks,
            'project_members': project_members,
            'add_member_form': add_member_form,
        },
    )


@login_required
def project_update(request, project_id):
    """Update an existing authorized project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    if not can_edit_project(request.user, project, org_membership):
        raise PermissionDenied('You do not have permission to edit this project.')

    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project, organization=project.organization)
        if form.is_valid():
            form.save()
            messages.success(request, f'Project "{project.name}" updated.')
            return redirect('project_detail', project_id=project.id)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = ProjectForm(instance=project, organization=project.organization)

    return render(request, 'projects/project_update.html', {'project': project, 'form': form})


@login_required
def project_delete(request, project_id):
    """Confirm and delete an authorized project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    if not can_edit_project(request.user, project, org_membership):
        raise PermissionDenied('You do not have permission to delete this project.')

    if request.method == 'POST':
        project_name = project.name
        project.delete()
        messages.success(request, f'Project "{project_name}" deleted.')
        return redirect('project_list')

    return render(request, 'projects/project_delete.html', {'project': project})


@login_required
@require_POST
def add_project_member(request, project_id):
    """Add an active organization member to an organization project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    if not project.organization_id:
        messages.error(request, 'Members can only be added to organization projects.')
        return redirect('project_detail', project_id=project.id)
    if not can_edit_project(request.user, project, org_membership):
        raise PermissionDenied('You do not have permission to manage project members.')

    form = AddProjectMemberForm(request.POST, project=project)
    if form.is_valid():
        target_membership = form.cleaned_data['membership']
        if target_membership.organization_id != project.organization_id:
            messages.error(request, 'Selected employee does not belong to this organization.')
            return redirect('project_detail', project_id=project.id)
        try:
            ProjectMember.objects.create(
                project=project,
                membership=target_membership,
                role=form.cleaned_data['role'],
            )
            messages.success(
                request,
                f'{target_membership.user.username} added to "{project.name}".',
            )
        except IntegrityError:
            messages.info(request, f'{target_membership.user.username} is already a member of this project.')
    else:
        for errs in form.errors.values():
            for err in errs:
                messages.error(request, err)

    return redirect('project_detail', project_id=project.id)


@login_required
@require_POST
def remove_project_member(request, project_id, member_id):
    """Remove a member from an organization project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    if not can_edit_project(request.user, project, org_membership):
        raise PermissionDenied('You do not have permission to manage project members.')

    pm = get_object_or_404(ProjectMember, pk=member_id, project=project)
    username = pm.membership.user.username
    pm.delete()
    messages.success(request, f'{username} removed from "{project.name}".')
    return redirect('project_detail', project_id=project.id)
