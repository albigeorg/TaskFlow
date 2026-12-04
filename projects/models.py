from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from organizations.models import Membership, Organization, Team


class Project(models.Model):
    """Project model supporting both personal workspaces and multi-tenant organizations."""

    STATUS_ACTIVE = 'active'
    STATUS_ON_HOLD = 'on_hold'
    STATUS_COMPLETED = 'completed'
    STATUS_ARCHIVED = 'archived'

    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_ON_HOLD, 'On Hold'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_ARCHIVED, 'Archived'),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='projects',
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='projects',
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='projects',
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_ACTIVE,
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['organization', 'status'], name='project_org_status_idx'),
        ]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError('End date cannot be earlier than start date.')
        if self.team_id:
            if not self.organization_id:
                raise ValidationError('A team can only be assigned to an organization project.')
            if self.team.organization_id != self.organization_id:
                raise ValidationError('Selected team must belong to the same organization.')

    def __str__(self):
        if self.organization_id:
            return f'{self.name} ({self.organization.name})'
        return self.name


class ProjectMember(models.Model):
    """Intermediary assigning an organization member to a project with a project-level role."""

    ROLE_MANAGER = 'manager'
    ROLE_CONTRIBUTOR = 'contributor'
    ROLE_VIEWER = 'viewer'

    ROLE_CHOICES = [
        (ROLE_MANAGER, 'Project Manager'),
        (ROLE_CONTRIBUTOR, 'Contributor'),
        (ROLE_VIEWER, 'Viewer'),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='project_members',
    )
    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name='project_memberships',
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_CONTRIBUTOR,
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['membership__user__username']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'membership'],
                name='unique_project_membership',
            ),
        ]
        indexes = [
            models.Index(fields=['project', 'role'], name='project_member_role_idx'),
        ]

    def clean(self):
        if self.project_id and self.membership_id:
            if not self.project.organization_id:
                raise ValidationError('Members can only be added to organization-scoped projects.')
            if self.membership.organization_id != self.project.organization_id:
                raise ValidationError('Project member must belong to the same organization as the project.')

    def __str__(self):
        return f'{self.membership.user.username} -> {self.project.name} ({self.get_role_display()})'
