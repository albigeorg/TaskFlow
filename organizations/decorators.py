from functools import wraps

from django.contrib.auth.decorators import login_required

from .services import get_org_and_membership_for_user, set_active_organization


def org_member_required(roles=None):
    """
    Decorator ensuring the user is authenticated, an active member of <org_slug>,
    and optionally holds one of the allowed organization roles.
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, org_slug, *args, **kwargs):
            organization, membership = get_org_and_membership_for_user(
                request.user,
                org_slug,
                required_roles=roles,
            )
            request.organization = organization
            request.membership = membership
            set_active_organization(request, organization)
            return view_func(request, org_slug, *args, **kwargs)

        return _wrapped

    return decorator
