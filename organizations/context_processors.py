from django.utils import timezone

from tasks.models import Notification
from .models import OrganizationInvitation
from .services import get_current_membership, get_user_active_memberships


def active_organization(request):
    """Provide active organization, memberships, invite counts, and unread notifications to templates."""
    if not hasattr(request, 'user') or not request.user.is_authenticated:
        return {}

    user_memberships = get_user_active_memberships(request.user)
    current_membership = get_current_membership(request)
    user_email = (request.user.email or '').strip().lower()
    pending_invites_count = 0
    if user_email:
        pending_invites_count = OrganizationInvitation.objects.filter(
            email__iexact=user_email,
            status=OrganizationInvitation.STATUS_PENDING,
            expires_at__gt=timezone.now(),
        ).count()

    unread_notifications_count = Notification.objects.filter(
        recipient=request.user, is_read=False
    ).count()

    return {
        'active_membership': current_membership,
        'active_organization': current_membership.organization if current_membership else None,
        'user_memberships': user_memberships,
        'pending_invites_count': pending_invites_count,
        'unread_notifications_count': unread_notifications_count,
    }
