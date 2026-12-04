from datetime import date, timedelta

from django.db.models import Case, F, IntegerField, Q, When
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from projects.services import get_authorized_project_or_404
from .models import Notification, Task, TaskActivity

SORT_OPTIONS = [
    ('newest', 'Newest First'),
    ('oldest', 'Oldest First'),
    ('due_asc', 'Due Date (Earliest First)'),
    ('due_desc', 'Due Date (Latest First)'),
    ('priority_high', 'Priority (High to Low)'),
    ('priority_low', 'Priority (Low to High)'),
]

SORT_KEYS = {key for key, _ in SORT_OPTIONS}

DEADLINE_OPTIONS = [
    ('overdue', 'Overdue'),
    ('today', 'Due Today'),
    ('upcoming', 'Upcoming (Next 7 Days)'),
    ('none', 'No Due Date'),
]


def _priority_rank_expression():
    return Case(
        When(priority=Task.PRIORITY_HIGH, then=0),
        When(priority=Task.PRIORITY_MEDIUM, then=1),
        When(priority=Task.PRIORITY_LOW, then=2),
        default=3,
        output_field=IntegerField(),
    )


def get_authorized_task_or_404(user, task_id):
    """
    Fetch a task by ID and verify the user is authorized to access its project.
    Non-members / unauthorized users receive Http404.
    Returns `(task, org_membership)`.
    """
    if not user or not user.is_authenticated:
        raise Http404('Task not found.')
    task = (
        Task.objects.select_related(
            'project',
            'project__owner',
            'project__organization',
            'project__team',
            'assigned_to__user',
            'created_by',
        )
        .filter(pk=task_id)
        .first()
    )
    if not task:
        raise Http404('Task not found.')
    _, org_membership = get_authorized_project_or_404(user, task.project_id)
    return task, org_membership


def record_task_activity(task, actor, action, description, old_value='', new_value=''):
    """Create an immutable audit entry in TaskActivity."""
    return TaskActivity.objects.create(
        task=task,
        actor=actor if (actor and actor.is_authenticated) else None,
        action=action,
        description=description,
        old_value=(old_value or '')[:255],
        new_value=(new_value or '')[:255],
    )


def notify_user(recipient, verb, message, organization=None, actor=None, target_url=''):
    """Create an in-app notification for `recipient`, skipping self-notifications."""
    if not recipient or (actor and recipient.id == actor.id):
        return None
    return Notification.objects.create(
        recipient=recipient,
        organization=organization,
        actor=actor if (actor and actor.is_authenticated) else None,
        verb=verb,
        message=message,
        target_url=target_url,
    )


def notify_task_stakeholders(task, actor, verb, message):
    """Notify task assignee and project owner/creator (excluding the actor)."""
    url = reverse('task_detail', args=[task.id])
    org = task.project.organization if task.project_id else None
    recipients = []
    if task.assigned_to_id:
        recipients.append(task.assigned_to.user)
    if task.created_by_id:
        recipients.append(task.created_by)
    if task.project_id and task.project.owner_id:
        recipients.append(task.project.owner)

    seen_ids = set()
    for user in recipients:
        if user and user.id not in seen_ids:
            seen_ids.add(user.id)
            notify_user(user, verb, message, organization=org, actor=actor, target_url=url)


def apply_task_query_controls(queryset, params):
    """Apply validated search, filter, and safe ordering options to a Task queryset."""
    search_query = (params.get('q') or '').strip()
    status_filter = (params.get('status') or '').strip()
    priority_filter = (params.get('priority') or '').strip()
    due_date_raw = (params.get('due_date') or '').strip()
    deadline_filter = (params.get('deadline') or '').strip()
    sort_key = (params.get('sort') or 'newest').strip()

    valid_statuses = {choice[0] for choice in Task.STATUS_CHOICES}
    valid_priorities = {choice[0] for choice in Task.PRIORITY_CHOICES}
    valid_deadlines = {choice[0] for choice in DEADLINE_OPTIONS}

    if search_query:
        queryset = queryset.filter(
            Q(title__icontains=search_query) | Q(description__icontains=search_query)
        )

    if status_filter in valid_statuses:
        queryset = queryset.filter(status=status_filter)
    else:
        status_filter = ''

    if priority_filter in valid_priorities:
        queryset = queryset.filter(priority=priority_filter)
    else:
        priority_filter = ''

    due_date_error = False
    if due_date_raw:
        try:
            parsed_due_date = date.fromisoformat(due_date_raw)
            queryset = queryset.filter(due_date=parsed_due_date)
        except ValueError:
            due_date_error = True
            due_date_raw = ''

    today = timezone.localdate()
    if deadline_filter in valid_deadlines:
        if deadline_filter == 'overdue':
            queryset = queryset.filter(due_date__lt=today).exclude(status=Task.STATUS_COMPLETED)
        elif deadline_filter == 'today':
            queryset = queryset.filter(due_date=today).exclude(status=Task.STATUS_COMPLETED)
        elif deadline_filter == 'upcoming':
            queryset = queryset.filter(
                due_date__gte=today,
                due_date__lte=today + timedelta(days=7),
            ).exclude(status=Task.STATUS_COMPLETED)
        elif deadline_filter == 'none':
            queryset = queryset.filter(due_date__isnull=True)
    else:
        deadline_filter = ''

    if sort_key not in SORT_KEYS:
        sort_key = 'newest'

    if sort_key == 'oldest':
        queryset = queryset.order_by('created_at')
    elif sort_key == 'due_asc':
        queryset = queryset.order_by(F('due_date').asc(nulls_last=True), '-created_at')
    elif sort_key == 'due_desc':
        queryset = queryset.order_by(F('due_date').desc(nulls_last=True), '-created_at')
    elif sort_key == 'priority_high':
        queryset = queryset.annotate(priority_rank=_priority_rank_expression()).order_by(
            'priority_rank',
            F('due_date').asc(nulls_last=True),
            '-created_at',
        )
    elif sort_key == 'priority_low':
        queryset = queryset.annotate(priority_rank=_priority_rank_expression()).order_by(
            '-priority_rank',
            F('due_date').asc(nulls_last=True),
            '-created_at',
        )
    else:
        queryset = queryset.order_by('-created_at')

    filters = {
        'q': search_query,
        'status': status_filter,
        'priority': priority_filter,
        'due_date': due_date_raw,
        'deadline': deadline_filter,
        'sort': sort_key,
    }
    return queryset, filters, due_date_error
