"""Celery background tasks for task notifications and deadline reminders."""

from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import Notification, Task


@shared_task
def send_due_soon_reminders():
    """Find active tasks due within the next 24 hours and notify their assigned employees."""
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    due_tasks = (
        Task.objects.filter(
            assigned_to__isnull=False,
            due_date__gte=today,
            due_date__lte=tomorrow,
        )
        .exclude(status=Task.STATUS_COMPLETED)
        .select_related('assigned_to__user', 'project', 'project__organization')
    )
    created_count = 0
    for task in due_tasks:
        user = task.assigned_to.user
        msg = f'Reminder: "{task.title}" in {task.project.name} is due on {task.due_date:%d %b %Y}.'
        Notification.objects.create(
            recipient=user,
            organization=task.project.organization,
            verb='deadline_reminder',
            message=msg,
            target_url=f'/tasks/tasks/{task.id}/',
        )
        if user.email:
            send_mail(
                subject=f'[TaskFlow] Deadline reminder: {task.title}',
                message=msg,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        created_count += 1
    return created_count
