import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify


def default_invitation_expiry():
    return timezone.now() + timedelta(days=7)


def validate_logo_file(file_obj):
    """Restrict organization logo uploads to safe image types and reasonable size."""
    if not file_obj:
        return
    max_bytes = 2 * 1024 * 1024
    if file_obj.size > max_bytes:
        raise ValidationError('Logo file size must not exceed 2 MB.')
    valid_extensions = ('.png', '.jpg', '.jpeg', '.webp')
    if not file_obj.name.lower().endswith(valid_extensions):
        raise ValidationError('Logo must be a PNG, JPG, JPEG, or WEBP image.')


class Organization(models.Model):
    """Represents a tenant company/workspace in TaskFlow."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(
        upload_to='organization_logos/',
        null=True,
        blank=True,
        validators=[validate_logo_file],
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_organizations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or 'organization'
            candidate = base_slug[:160]
            counter = 1
            while Organization.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                suffix = f'-{counter}'
                candidate = f'{base_slug[:170 - len(suffix)]}{suffix}'
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Membership(models.Model):
    """Links a user to an organization with an organization-scoped role."""

    ROLE_ADMIN = 'admin'
    ROLE_TEAM_LEAD = 'team_lead'
    ROLE_EMPLOYEE = 'employee'

    ROLE_CHOICES = [
        (ROLE_ADMIN, 'Company Admin'),
        (ROLE_TEAM_LEAD, 'Team Lead'),
        (ROLE_EMPLOYEE, 'Employee'),
    ]

    STATUS_ACTIVE = 'active'
    STATUS_INVITED = 'invited'
    STATUS_SUSPENDED = 'suspended'

    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_INVITED, 'Invited'),
        (STATUS_SUSPENDED, 'Suspended'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_EMPLOYEE,
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_ACTIVE,
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_membership_invitations',
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['organization__name', 'user__username']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'organization'],
                name='unique_user_organization_membership',
            ),
        ]
        indexes = [
            models.Index(fields=['organization', 'role', 'status'], name='org_role_status_idx'),
        ]

    @property
    def is_admin(self) -> bool:
        return self.status == self.STATUS_ACTIVE and self.role == self.ROLE_ADMIN

    @property
    def is_team_lead(self) -> bool:
        return self.status == self.STATUS_ACTIVE and self.role == self.ROLE_TEAM_LEAD

    def __str__(self):
        return f'{self.user.username} @ {self.organization.name} ({self.get_role_display()})'


class OrganizationInvitation(models.Model):
    """Email-scoped token invitation to join a specific organization."""

    STATUS_PENDING = 'pending'
    STATUS_ACCEPTED = 'accepted'
    STATUS_REVOKED = 'revoked'
    STATUS_EXPIRED = 'expired'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_REVOKED, 'Revoked'),
        (STATUS_EXPIRED, 'Expired'),
    ]

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='invitations',
    )
    email = models.EmailField()
    role = models.CharField(
        max_length=20,
        choices=Membership.ROLE_CHOICES,
        default=Membership.ROLE_EMPLOYEE,
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='organization_invitations',
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=default_invitation_expiry)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'email'],
                condition=Q(status='pending'),
                name='unique_pending_org_invite',
            ),
        ]

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    def save(self, *args, **kwargs):
        self.email = (self.email or '').strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Invite({self.email} -> {self.organization.name}, {self.status})'


class Team(models.Model):
    """A group of members within a single organization."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='teams',
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    team_lead = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='led_teams',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_teams',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['organization', 'name'],
                name='unique_team_name_per_org',
            ),
        ]

    def __str__(self):
        return f'{self.name} @ {self.organization.name}'


class TeamMember(models.Model):
    """Intermediary linking an active Membership to a Team."""

    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='team_members',
    )
    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name='team_memberships',
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['membership__user__username']
        constraints = [
            models.UniqueConstraint(
                fields=['team', 'membership'],
                name='unique_team_member',
            ),
        ]
        indexes = [
            models.Index(fields=['team', 'membership'], name='team_member_idx'),
        ]

    def clean(self):
        """Ensure the membership belongs to the same organization as the team."""
        if self.team_id and self.membership_id:
            if self.membership.organization_id != self.team.organization_id:
                raise ValidationError(
                    'Team member must be an active member of the same organization as the team.'
                )

    def __str__(self):
        return f'{self.membership.user.username} in {self.team.name}'
