from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from organizations.models import Membership
from organizations.services import get_current_membership
from projects.services import (
    can_manage_project_tasks,
    can_modify_task,
    can_update_task_progress,
    get_accessible_projects,
    get_authorized_project_or_404,
)
from .forms import TaskAttachmentForm, TaskCommentForm, TaskForm
from .models import Notification, Task, TaskActivity, TaskAttachment, TaskComment
from .services import (
    DEADLINE_OPTIONS,
    SORT_OPTIONS,
    apply_task_query_controls,
    get_authorized_task_or_404,
    notify_task_stakeholders,
    notify_user,
    record_task_activity,
)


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
    """Create a task inside an authorized project (Admin, Team Lead, or project manager/owner)."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    if not can_manage_project_tasks(request.user, project, org_membership):
        raise PermissionDenied('You do not have permission to create tasks in this project.')

    if request.method == 'POST':
        form = TaskForm(request.POST, project=project)
        if form.is_valid():
            task = form.save(commit=False)
            task.project = project
            task.created_by = request.user
            task.save()
            record_task_activity(
                task,
                request.user,
                TaskActivity.ACTION_CREATED,
                f'Created task "{task.title}".',
            )
            if task.assigned_to_id:
                record_task_activity(
                    task,
                    request.user,
                    TaskActivity.ACTION_ASSIGNED,
                    f'Assigned to {task.assigned_to.user.username}.',
                    new_value=task.assigned_to.user.username,
                )
                notify_user(
                    task.assigned_to.user,
                    'task_assigned',
                    f'{request.user.username} assigned you to "{task.title}" in {project.name}.',
                    organization=project.organization,
                    actor=request.user,
                    target_url=reverse('task_detail', args=[task.id]),
                )
            messages.success(request, f'Task "{task.title}" created.')
            return redirect('list_task', project_id=project.id)
        messages.error(request, 'Please correct the task details below.')
    else:
        form = TaskForm(project=project)

    return render(
        request,
        'tasks/create_tasks.html',
        {'project': project, 'form': form},
    )


@login_required
def list_task(request, project_id):
    """List, search, filter, and sort tasks for an authorized project."""
    project, org_membership = get_authorized_project_or_404(request.user, project_id)
    qs = project.tasks.select_related('project', 'assigned_to__user')
    assigned_filter = (request.GET.get('assigned') or '').strip()
    if assigned_filter == 'me' and org_membership:
        qs = qs.filter(assigned_to=org_membership)
    elif assigned_filter == 'unassigned':
        qs = qs.filter(assigned_to__isnull=True)
    else:
        assigned_filter = ''

    project_tasks, filters, due_date_error = apply_task_query_controls(qs, request.GET)
    if due_date_error:
        messages.warning(request, 'Ignored invalid due date filter.')

    can_manage_tasks = can_manage_project_tasks(request.user, project, org_membership)
    org_members = (
        Membership.objects.filter(
            organization=project.organization,
            status=Membership.STATUS_ACTIVE,
        )
        .select_related('user')
        .order_by('user__username')
        if project.organization_id and can_manage_tasks
        else Membership.objects.none()
    )

    return render(
        request,
        'tasks/list_tasks.html',
        {
            'project': project,
            'project_tasks': project_tasks,
            'filters': filters,
            'assigned_filter': assigned_filter,
            'status_choices': Task.STATUS_CHOICES,
            'priority_choices': Task.PRIORITY_CHOICES,
            'deadline_options': DEADLINE_OPTIONS,
            'sort_options': SORT_OPTIONS,
            'can_manage_tasks': can_manage_tasks,
            'org_members': org_members,
            'has_active_filters': any(
                [
                    filters['q'],
                    filters['status'],
                    filters['priority'],
                    filters['due_date'],
                    filters['deadline'],
                    assigned_filter,
                    filters['sort'] != 'newest',
                ]
            ),
        },
    )


@login_required
def my_tasks(request):
    """List, search, filter, and sort tasks across authorized projects (with assigned workload filter)."""
    active_membership = get_current_membership(request)
    user_projects = get_accessible_projects(request.user, active_membership).order_by('name')

    if active_membership:
        base_qs = Task.objects.filter(project__in=user_projects).select_related(
            'project', 'assigned_to__user'
        )
    else:
        base_qs = Task.objects.filter(
            project__owner=request.user, project__organization__isnull=True
        ).select_related('project')

    assigned_filter = (request.GET.get('assigned') or '').strip()
    if assigned_filter == 'me' and active_membership:
        base_qs = base_qs.filter(assigned_to=active_membership)
    elif assigned_filter == 'unassigned' and active_membership:
        base_qs = base_qs.filter(assigned_to__isnull=True)
    else:
        assigned_filter = ''

    tasks_qs, filters, due_date_error = apply_task_query_controls(base_qs, request.GET)
    if due_date_error:
        messages.warning(request, 'Ignored invalid due date filter.')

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
            'assigned_filter': assigned_filter,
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
                    assigned_filter,
                    filters['sort'] != 'newest',
                ]
            ),
        },
    )


@login_required
def task_detail(request, task_id):
    """Show complete task details, inline controls, comments, attachments, and activity log."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    can_manage = can_modify_task(request.user, task, org_membership)
    can_progress = can_update_task_progress(request.user, task, org_membership)

    comments = task.comments.filter(is_deleted=False).select_related('author')
    activities = task.activities.select_related('actor')[:30]
    attachments = task.attachments.select_related('uploaded_by')

    org_members = (
        Membership.objects.filter(
            organization=task.project.organization,
            status=Membership.STATUS_ACTIVE,
        )
        .select_related('user')
        .order_by('user__username')
        if task.project.organization_id and can_manage
        else Membership.objects.none()
    )

    return render(
        request,
        'tasks/task_detail.html',
        {
            'task': task,
            'can_manage': can_manage,
            'can_progress': can_progress,
            'status_choices': Task.STATUS_CHOICES,
            'priority_choices': Task.PRIORITY_CHOICES,
            'org_members': org_members,
            'comments': comments,
            'activities': activities,
            'attachments': attachments,
            'comment_form': TaskCommentForm(),
            'attachment_form': TaskAttachmentForm(),
        },
    )


@login_required
def task_update(request, task_id):
    """Update task attributes when the user has management permissions on the task."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_modify_task(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to edit this task.')

    old_assignee_id = task.assigned_to_id
    old_title = task.title

    if request.method == 'POST':
        form = TaskForm(request.POST, instance=task, project=task.project)
        if form.is_valid():
            updated = form.save()
            record_task_activity(
                updated,
                request.user,
                TaskActivity.ACTION_UPDATED,
                f'Updated task details ({updated.title}).',
                old_value=old_title,
                new_value=updated.title,
            )
            if updated.assigned_to_id != old_assignee_id and updated.assigned_to_id:
                record_task_activity(
                    updated,
                    request.user,
                    TaskActivity.ACTION_ASSIGNED,
                    f'Assigned to {updated.assigned_to.user.username}.',
                    new_value=updated.assigned_to.user.username,
                )
                notify_user(
                    updated.assigned_to.user,
                    'task_assigned',
                    f'{request.user.username} assigned you to "{updated.title}".',
                    organization=updated.project.organization,
                    actor=request.user,
                    target_url=reverse('task_detail', args=[updated.id]),
                )
            messages.success(request, f'Task "{updated.title}" updated.')
            return _safe_redirect_target(request, 'list_task', project_id=updated.project.id)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = TaskForm(instance=task, project=task.project)

    return render(
        request,
        'tasks/task_update.html',
        {'task': task, 'form': form},
    )


@login_required
def task_delete(request, task_id):
    """Confirm and delete a task (authorized task managers only)."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_modify_task(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to delete this task.')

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
    """Validate and apply an explicit POST status transition."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_update_task_progress(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to update this task status.')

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

    old_label = task.get_status_display()
    task.status = new_status
    task.save(update_fields=['status', 'updated_at'])
    new_label = task.get_status_display()

    record_task_activity(
        task,
        request.user,
        TaskActivity.ACTION_STATUS_CHANGED,
        f'Status changed from {old_label} to {new_label}.',
        old_value=old_label,
        new_value=new_label,
    )
    notify_task_stakeholders(
        task,
        request.user,
        'status_changed',
        f'{request.user.username} changed "{task.title}" to {new_label}.',
    )
    messages.success(request, f'Task "{task.title}" marked as {new_label}.')
    return _safe_redirect_target(request, 'list_task', project_id=task.project.id)


@login_required
@require_POST
def update_task_priority(request, task_id):
    """Validate and update priority via explicit POST request."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_update_task_progress(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to update this task priority.')

    valid_priorities = dict(Task.PRIORITY_CHOICES)
    new_priority = request.POST.get('priority', '').strip()

    if new_priority not in valid_priorities:
        messages.error(request, 'Invalid task priority selected.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    if new_priority == task.priority:
        messages.info(request, f'Task "{task.title}" priority is already {task.get_priority_display()}.')
        return _safe_redirect_target(request, 'list_task', project_id=task.project.id)

    old_label = task.get_priority_display()
    task.priority = new_priority
    task.save(update_fields=['priority', 'updated_at'])
    new_label = task.get_priority_display()

    record_task_activity(
        task,
        request.user,
        TaskActivity.ACTION_PRIORITY_CHANGED,
        f'Priority changed from {old_label} to {new_label}.',
        old_value=old_label,
        new_value=new_label,
    )
    messages.success(request, f'Task "{task.title}" priority updated to {new_label}.')
    return _safe_redirect_target(request, 'list_task', project_id=task.project.id)


@login_required
@require_POST
def assign_task(request, task_id):
    """Assign or unassign an organization employee to a task."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_modify_task(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to assign this task.')
    if not task.project.organization_id:
        messages.error(request, 'Task assignment is available for organization projects.')
        return _safe_redirect_target(request, 'task_detail', task_id=task.id)

    assignee_id = (request.POST.get('assigned_to') or '').strip()
    old_assignee = task.assigned_to.user.username if task.assigned_to_id else 'Unassigned'

    if not assignee_id:
        task.assigned_to = None
        task.save(update_fields=['assigned_to', 'updated_at'])
        record_task_activity(
            task,
            request.user,
            TaskActivity.ACTION_ASSIGNED,
            'Unassigned task.',
            old_value=old_assignee,
            new_value='Unassigned',
        )
        messages.success(request, f'Unassigned "{task.title}".')
        return _safe_redirect_target(request, 'task_detail', task_id=task.id)

    target_membership = Membership.objects.filter(
        pk=assignee_id,
        organization_id=task.project.organization_id,
        status=Membership.STATUS_ACTIVE,
    ).select_related('user').first()

    if not target_membership:
        messages.error(request, 'Selected assignee is not an active member of this organization.')
        return _safe_redirect_target(request, 'task_detail', task_id=task.id)

    task.assigned_to = target_membership
    task.save(update_fields=['assigned_to', 'updated_at'])

    record_task_activity(
        task,
        request.user,
        TaskActivity.ACTION_ASSIGNED,
        f'Assigned task to {target_membership.user.username}.',
        old_value=old_assignee,
        new_value=target_membership.user.username,
    )
    notify_user(
        target_membership.user,
        'task_assigned',
        f'{request.user.username} assigned you to "{task.title}" in {task.project.name}.',
        organization=task.project.organization,
        actor=request.user,
        target_url=reverse('task_detail', args=[task.id]),
    )
    messages.success(request, f'Task "{task.title}" assigned to {target_membership.user.username}.')
    return _safe_redirect_target(request, 'task_detail', task_id=task.id)


@login_required
@require_POST
def add_task_comment(request, task_id):
    """Post a collaboration comment on an authorized task."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_update_task_progress(request.user, task, org_membership) and not org_membership:
        if task.project.owner_id != request.user.id:
            raise PermissionDenied('You do not have permission to comment on this task.')

    form = TaskCommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.task = task
        comment.author = request.user
        comment.save()
        record_task_activity(
            task,
            request.user,
            TaskActivity.ACTION_COMMENTED,
            f'Commented on "{task.title}".',
        )
        notify_task_stakeholders(
            task,
            request.user,
            'commented',
            f'{request.user.username} commented on "{task.title}".',
        )
        messages.success(request, 'Comment added.')
    else:
        for err in form.errors.get('body', []):
            messages.error(request, err)

    return redirect('task_detail', task_id=task.id)


@login_required
@require_POST
def delete_task_comment(request, task_id, comment_id):
    """Soft-delete a comment (author or task manager/admin)."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    comment = get_object_or_404(TaskComment, pk=comment_id, task=task, is_deleted=False)
    if comment.author_id != request.user.id and not can_modify_task(request.user, task, org_membership):
        raise PermissionDenied('You can only delete your own comments.')

    comment.is_deleted = True
    comment.save(update_fields=['is_deleted', 'updated_at'])
    messages.success(request, 'Comment deleted.')
    return redirect('task_detail', task_id=task.id)


@login_required
@require_POST
def upload_task_attachment(request, task_id):
    """Upload a validated attachment to an authorized task."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    if not can_update_task_progress(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to upload attachments to this task.')

    form = TaskAttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        uploaded_file = form.cleaned_data['file']
        attachment = form.save(commit=False)
        attachment.task = task
        attachment.uploaded_by = request.user
        attachment.original_name = Path(uploaded_file.name).name[:255]
        attachment.file_size = uploaded_file.size
        attachment.save()
        record_task_activity(
            task,
            request.user,
            TaskActivity.ACTION_ATTACHMENT_ADDED,
            f'Uploaded attachment "{attachment.original_name}".',
            new_value=attachment.original_name,
        )
        messages.success(request, f'Attachment "{attachment.original_name}" uploaded.')
    else:
        for errs in form.errors.values():
            for err in errs:
                messages.error(request, err)

    return redirect('task_detail', task_id=task.id)


@login_required
@require_POST
def delete_task_attachment(request, task_id, attachment_id):
    """Delete a task attachment (uploader or task manager)."""
    task, org_membership = get_authorized_task_or_404(request.user, task_id)
    attachment = get_object_or_404(TaskAttachment, pk=attachment_id, task=task)
    if attachment.uploaded_by_id != request.user.id and not can_modify_task(request.user, task, org_membership):
        raise PermissionDenied('You do not have permission to remove this attachment.')

    name = attachment.original_name
    attachment.file.delete(save=False)
    attachment.delete()
    messages.success(request, f'Attachment "{name}" deleted.')
    return redirect('task_detail', task_id=task.id)


@login_required
def notification_list(request):
    """Display the authenticated user's notifications."""
    notifications = Notification.objects.filter(recipient=request.user).select_related(
        'actor', 'organization'
    )[:50]
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return render(
        request,
        'tasks/notifications.html',
        {'notifications': notifications, 'unread_count': unread_count},
    )


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    """Mark a single notification as read (recipient-scoped)."""
    notification = get_object_or_404(Notification, pk=notification_id, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])
    if notification.target_url and url_has_allowed_host_and_scheme(
        url=notification.target_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(notification.target_url)
    return redirect('notifications')


@login_required
@require_POST
def mark_all_notifications_read(request):
    """Mark all unread notifications for the current user as read."""
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications')
