from datetime import timedelta

from django.db import models
from django.utils import timezone

from projects.models import Project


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
