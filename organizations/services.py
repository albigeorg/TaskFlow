from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import transaction
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from .models import Membership, Organization, OrganizationInvitation

ACTIVE_ORG_SESSION_KEY = 'active_organization_id'


def set_active_organization(request, organization: Organization) -> None:
    """Persist the user's selected active organization ID in the session."""
    request.session[ACTIVE_ORG_SESSION_KEY] = organization.id


def get_user_active_memberships(user):
    """Return all active organization memberships for an authenticated user."""
    if not user or not user.is_authenticated:
        return Membership.objects.none()
    return (
        Membership.objects.filter(user=user, status=Membership.STATUS_ACTIVE)
        .select_related('organization')
        .order_by('organization__name')
    )


def get_current_membership(request):
    """Resolve the user's currently active organization membership safely."""
    memberships = get_user_active_memberships(request.user)
    if not memberships.exists():
        request.session.pop(ACTIVE_ORG_SESSION_KEY, None)
        return None

    active_org_id = request.session.get(ACTIVE_ORG_SESSION_KEY)
    if active_org_id:
        selected = memberships.filter(organization_id=active_org_id).first()
        if selected:
            return selected

    first_membership = memberships.first()
    set_active_organization(request, first_membership.organization)
    return first_membership


def get_org_and_membership_for_user(user, org_slug: str, required_roles=None):
    """
    Fetch an organization by slug strictly scoped to the user's active membership.

    Raises Http404 when the user is not an active member (preventing tenant enumeration / IDOR),
    and raises PermissionDenied (403) when the member lacks the required role.
    """
    if not user or not user.is_authenticated:
        raise Http404('Organization not found.')

    membership = (
        Membership.objects.select_related('organization', 'user')
        .filter(
            organization__slug=org_slug,
            user=user,
            status=Membership.STATUS_ACTIVE,
        )
        .first()
    )
    if not membership:
        raise Http404('Organization not found.')

    if required_roles and membership.role not in required_roles:
        raise PermissionDenied('You do not have permission to perform this action in this organization.')

    return membership.organization, membership


def is_last_active_admin(organization: Organization, membership: Membership) -> bool:
    """Return True if membership is the sole active Company Admin in the organization."""
    if not membership.is_admin:
        return False
    return (
        Membership.objects.filter(
            organization=organization,
            role=Membership.ROLE_ADMIN,
            status=Membership.STATUS_ACTIVE,
        )
        .exclude(pk=membership.pk)
        .count()
        == 0
    )


def create_organization_with_admin(user, organization_form) -> Organization:
    """Atomically create an Organization and assign the creator as Company Admin."""
    with transaction.atomic():
        organization = organization_form.save(commit=False)
        organization.created_by = user
        organization.save()
        Membership.objects.create(
            user=user,
            organization=organization,
            role=Membership.ROLE_ADMIN,
            status=Membership.STATUS_ACTIVE,
        )
    return organization


def send_invitation_email(request, invitation: OrganizationInvitation) -> None:
    """Dispatch an invitation email containing the unique token URL."""
    accept_url = request.build_absolute_uri(
        reverse('organizations:accept_invitation', args=[invitation.token])
    )
    subject = f'Invitation to join {invitation.organization.name} on TaskFlow'
    body = (
        f'Hello,\n\n'
        f'You have been invited to join "{invitation.organization.name}" on TaskFlow '
        f'as {invitation.get_role_display()}.\n\n'
        f'Accept your invitation here:\n{accept_url}\n\n'
        f'This invitation expires on {invitation.expires_at:%d %b %Y %H:%M UTC}.\n'
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
        fail_silently=True,
    )


def accept_organization_invitation(user, invitation: OrganizationInvitation) -> Membership:
    """Validate email ownership and expiry, then activate the user's organization membership."""
    if invitation.status != OrganizationInvitation.STATUS_PENDING:
        raise PermissionDenied('This invitation is no longer active.')

    if invitation.is_expired:
        invitation.status = OrganizationInvitation.STATUS_EXPIRED
        invitation.save(update_fields=['status'])
        raise PermissionDenied('This invitation has expired.')

    user_email = (user.email or '').strip().lower()
    if not user_email or user_email != invitation.email.lower():
        raise PermissionDenied('This invitation was issued for a different email address.')

    with transaction.atomic():
        membership, created = Membership.objects.get_or_create(
            user=user,
            organization=invitation.organization,
            defaults={
                'role': invitation.role,
                'status': Membership.STATUS_ACTIVE,
                'invited_by': invitation.invited_by,
            },
        )
        if not created:
            membership.role = invitation.role
            membership.status = Membership.STATUS_ACTIVE
            membership.invited_by = invitation.invited_by
            membership.save(update_fields=['role', 'status', 'invited_by', 'updated_at'])

        invitation.status = OrganizationInvitation.STATUS_ACCEPTED
        invitation.save(update_fields=['status'])

    return membership
