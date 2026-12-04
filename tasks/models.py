from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from organizations.models import Membership, Organization
from projects.models import Project

ALLOWED_ATTACHMENT_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.webp', '.gif',
    '.pdf', '.txt', '.md', '.csv', '.docx', '.xlsx', '.zip',
}
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024


def validate_task_attachment(file_obj):
    """Enforce allowed extensions and size cap (5 MB) on task file uploads."""
    if not file_obj:
        return
    if file_obj.size > MAX_ATTACHMENT_BYTES:
        raise ValidationError('Attachment file size must not exceed 5 MB.')
    if file_obj.size == 0:
        raise ValidationError('Attachment file cannot be empty.')
    ext = Path(file_obj.name).suffix.lower()
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValidationError(
            f'Unsupported file type "{ext or "unknown"}". Allowed: PNG, JPG, PDF, TXT, MD, CSV, DOCX, XLSX, ZIP.'
        )


class Task(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_COMPLETED, 'Completed'),
    ]

    ALLOWED_STATUS_TRANSITIONS = {
        STATUS_PENDING: {STATUS_IN_PROGRESS, STATUS_COMPLETED},
        STATUS_IN_PROGRESS: {STATUS_COMPLETED},
        STATUS_COMPLETED: {STATUS_IN_PROGRESS, STATUS_PENDING},
    }

    PRIORITY_LOW = 'low'
    PRIORITY_MEDIUM = 'medium'
    PRIORITY_HIGH = 'high'

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, 'Low'),
        (PRIORITY_MEDIUM, 'Medium'),
        (PRIORITY_HIGH, 'High'),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tasks',
    )
    assigned_to = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tasks',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_tasks',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default=PRIORITY_MEDIUM,
    )
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['project', 'status'], name='task_proj_status_idx'),
            models.Index(fields=['assigned_to', 'status'], name='task_assign_status_idx'),
            models.Index(fields=['due_date'], name='task_due_date_idx'),
        ]

    def clean(self):
        if self.assigned_to_id:
            if not self.project_id or not self.project.organization_id:
                raise ValidationError('Tasks can only be assigned to members in organization projects.')
            if self.assigned_to.organization_id != self.project.organization_id:
                raise ValidationError('Assignee must belong to the same organization as the project.')
            if self.assigned_to.status != Membership.STATUS_ACTIVE:
                raise ValidationError('Assignee must be an active organization member.')

    def can_transition_to(self, target_status: str) -> bool:
        """Return True if transitioning from current status to target_status is allowed."""
        return target_status in self.ALLOWED_STATUS_TRANSITIONS.get(self.status, set())

    @property
    def is_overdue(self) -> bool:
        if not self.due_date or self.status == self.STATUS_COMPLETED:
            return False
        return self.due_date < timezone.localdate()

    @property
    def is_due_today(self) -> bool:
        if not self.due_date or self.status == self.STATUS_COMPLETED:
            return False
        return self.due_date == timezone.localdate()

    @property
    def is_due_soon(self) -> bool:
        if not self.due_date or self.status == self.STATUS_COMPLETED:
            return False
        today = timezone.localdate()
        return today < self.due_date <= today + timedelta(days=3)

    def __str__(self):
        return self.title


class TaskComment(models.Model):
    """Discussion comment attached to a task with soft-delete support."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='task_comments',
    )
    body = models.TextField()
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        who = self.author.username if self.author else 'unknown'
        return f'Comment by {who} on {self.task.title}'


class TaskActivity(models.Model):
    """Immutable audit log of task lifecycle changes."""

    ACTION_CREATED = 'created'
    ACTION_UPDATED = 'updated'
    ACTION_STATUS_CHANGED = 'status_changed'
    ACTION_PRIORITY_CHANGED = 'priority_changed'
    ACTION_ASSIGNED = 'assigned'
    ACTION_COMMENTED = 'commented'
    ACTION_ATTACHMENT_ADDED = 'attachment_added'

    ACTION_CHOICES = [
        (ACTION_CREATED, 'Created'),
        (ACTION_UPDATED, 'Updated'),
        (ACTION_STATUS_CHANGED, 'Status Changed'),
        (ACTION_PRIORITY_CHANGED, 'Priority Changed'),
        (ACTION_ASSIGNED, 'Assigned'),
        (ACTION_COMMENTED, 'Commented'),
        (ACTION_ATTACHMENT_ADDED, 'Attachment Added'),
    ]

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='activities')
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='task_activities',
    )
    action = models.CharField(max_length=32, choices=ACTION_CHOICES)
    description = models.TextField()
    old_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['task', '-created_at'], name='task_activity_idx'),
        ]

    def __str__(self):
        return f'{self.action}: {self.task.title}'


class TaskAttachment(models.Model):
    """Validated file attachment belonging to a task."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='attachments')
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='task_attachments',
    )
    file = models.FileField(
        upload_to='task_attachments/%Y/%m/',
        validators=[validate_task_attachment],
    )
    original_name = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.original_name} ({self.task.title})'


class Notification(models.Model):
    """In-app notification for task assignment, comments, status changes, and deadlines."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='triggered_notifications',
    )
    verb = models.CharField(max_length=64)
    message = models.TextField()
    target_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at'], name='notif_recip_read_idx'),
        ]

    def __str__(self):
        return f'Notification({self.recipient.username}: {self.verb})'
