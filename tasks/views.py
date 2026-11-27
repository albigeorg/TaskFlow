from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from projects.models import Project
from .forms import TaskForm
from .models import Task
from .services import DEADLINE_OPTIONS, SORT_OPTIONS, apply_task_query_controls


def _safe_redirect_target(request, fallback_url_name, **kwargs):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback_url_name, **kwargs)


@login_required
def create_tasks(request, project_id):
    """Create a task inside a project owned by the current user."""
    project = get_object_or_404(Project, id=project_id, owner=request.user)

    if request.method == 'POST':
        form = TaskForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.project = project
            task.save()
            messages.success(request, f'Task "{task.title}" created.')
            return redirect('list_task', project_id=project.id)
        messages.error(request, 'Please correct the task details below.')
    else:
        form = TaskForm()

    return render(
        request,
        'tasks/create_tasks.html',
        {'project': project, 'form': form},
    )


@login_required
def list_task(request, project_id):
    """List, search, filter, and sort tasks for a project owned by the current user."""
    project = get_object_or_404(Project, id=project_id, owner=request.user)
    project_tasks, filters, due_date_error = apply_task_query_controls(
        project.tasks.select_related('project'),
        request.GET,
    )
    if due_date_error:
        messages.warning(request, 'Ignored invalid due date filter.')

    return render(
        request,
        'tasks/list_tasks.html',
        {
            'project': project,
            'project_tasks': project_tasks,
            'filters': filters,
            'status_choices': Task.STATUS_CHOICES,
            'priority_choices': Task.PRIORITY_CHOICES,
            'deadline_options': DEADLINE_OPTIONS,
            'sort_options': SORT_OPTIONS,
            'has_active_filters': any(
                [
                    filters['q'],
                    filters['status'],
                    filters['priority'],
                    filters['due_date'],
                    filters['deadline'],
                    filters['sort'] != 'newest',
                ]
            ),
        },
    )


@login_required
def my_tasks(request):
    """List, search, filter, and sort all tasks across projects owned by the user."""
    tasks_qs, filters, due_date_error = apply_task_query_controls(
        Task.objects.filter(project__owner=request.user).select_related('project'),
        request.GET,
    )
    if due_date_error:
        messages.warning(request, 'Ignored invalid due date filter.')

    user_projects = Project.objects.filter(owner=request.user).order_by('name')
    selected_project_id = (request.GET.get('project') or '').strip()
    if selected_project_id.isdigit():
        tasks_qs = tasks_qs.filter(project_id=int(selected_project_id))
    else:
        selected_project_id = ''

    return render(
        request,
        'tasks/my_tasks.html',
        {
            'project_tasks': tasks_qs,
            'user_projects': user_projects,
            'selected_project_id': selected_project_id,
            'filters': filters,
            'status_choices': Task.STATUS_CHOICES,
            'priority_choices': Task.PRIORITY_CHOICES,
            'deadline_options': DEADLINE_OPTIONS,
            'sort_options': SORT_OPTIONS,
            'has_active_filters': any(
                [
                    filters['q'],
                    filters['status'],
                    filters['priority'],
                    filters['due_date'],
                    filters['deadline'],
                    selected_project_id,
                    filters['sort'] != 'newest',
                ]
            ),
        },
    )


@login_required
def task_update(request, task_id):
    """Update a task belonging to a project owned by the current user."""
    task = get_object_or_404(Task, id=task_id, project__owner=request.user)

    if request.method == 'POST':
        form = TaskForm(request.POST, instance=task)
        if form.is_valid():
            form.save()
            messages.success(request, f'Task "{task.title}" updated.')
            return _safe_redirect_target(request, 'list_task', project_id=task.project.id)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = TaskForm(instance=task)

    return render(
        request,
        'tasks/task_update.html',
        {'task': task, 'form': form},
    )


@login_required
def task_delete(request, task_id):
    """Confirm and delete a task belonging to a project owned by the current user."""
    task = get_object_or_404(Task, id=task_id, project__owner=request.user)

    if request.method == 'POST':
        project_id = task.project.id
        task_title = task.title
        task.delete()
        messages.success(request, f'Task "{task_title}" deleted.')
        return _safe_redirect_target(request, 'list_task', project_id=project_id)

    return render(request, 'tasks/task_delete.html', {'task': task})


@login_required
@require_POST
def update_task_status(request, task_id):
    """Validate and apply an explicit POST status transition for a user-owned task."""
    task = get_object_or_404(Task, id=task_id, project__owner=request.user)
    valid_statuses = dict(Task.STATUS_CHOICES)
    new_status = request.POST.get('status', '').strip()

    if new_status not in valid_statuses:
        messages.error(request, 'Invalid task status selected.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    if new_status == task.status:
        messages.info(request, f'Task "{task.title}" is already {task.get_status_display()}.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    if not task.can_transition_to(new_status):
        messages.error(
            request,
            f'Cannot change status from {task.get_status_display()} to {valid_statuses[new_status]}.',
        )
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    task.status = new_status
    task.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'Task "{task.title}" marked as {task.get_status_display()}.')
    return _safe_redirect_target(request, 'list_task', project_id=task.project.id)


@login_required
@require_POST
def update_task_priority(request, task_id):
    """Validate and update priority via explicit POST request for a user-owned task."""
    task = get_object_or_404(Task, id=task_id, project__owner=request.user)
    valid_priorities = dict(Task.PRIORITY_CHOICES)
    new_priority = request.POST.get('priority', '').strip()

    if new_priority not in valid_priorities:
        messages.error(request, 'Invalid task priority selected.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    if new_priority == task.priority:
        messages.info(request, f'Task "{task.title}" priority is already {task.get_priority_display()}.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    task.priority = new_priority
    task.save(update_fields=['priority', 'updated_at'])
    messages.success(request, f'Task "{task.title}" priority updated to {task.get_priority_display()}.')
    return _safe_redirect_target(request, 'list_task', project_id=task.project.id)
