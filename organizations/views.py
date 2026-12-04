from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import org_member_required
from .forms import OrganizationForm, OrganizationInviteForm
from .models import Membership, OrganizationInvitation
from .services import (
    ACTIVE_ORG_SESSION_KEY,
    accept_organization_invitation,
    create_organization_with_admin,
    get_org_and_membership_for_user,
    get_user_active_memberships,
    is_last_active_admin,
    send_invitation_email,
    set_active_organization,
)


@login_required
def organization_list(request):
    """List organizations the user belongs to and any pending invitations for their email."""
    memberships = get_user_active_memberships(request.user)
    user_email = (request.user.email or '').strip().lower()
    pending_invitations = OrganizationInvitation.objects.none()
    if user_email:
        pending_invitations = (
            OrganizationInvitation.objects.filter(
                email__iexact=user_email,
                status=OrganizationInvitation.STATUS_PENDING,
                expires_at__gt=timezone.now(),
            )
            .select_related('organization', 'invited_by')
            .order_by('-created_at')
        )

    return render(
        request,
        'organizations/organization_list.html',
        {
            'memberships': memberships,
            'pending_invitations': pending_invitations,
        },
    )


@login_required
def create_organization(request):
    """Create a new company/organization and assign the creator as Company Admin."""
    if request.method == 'POST':
        form = OrganizationForm(request.POST, request.FILES)
        if form.is_valid():
            organization = create_organization_with_admin(request.user, form)
            set_active_organization(request, organization)
            messages.success(request, f'Organization "{organization.name}" created.')
            return redirect('organizations:dashboard', org_slug=organization.slug)
        messages.error(request, 'Please correct the organization details below.')
    else:
        form = OrganizationForm()

    return render(request, 'organizations/create_organization.html', {'form': form})


@login_required
@require_POST
def switch_organization(request, org_slug):
    """Switch the active organization stored in the user's session."""
    organization, _ = get_org_and_membership_for_user(request.user, org_slug)
    set_active_organization(request, organization)
    messages.success(request, f'Switched active organization to "{organization.name}".')
    return redirect('organizations:dashboard', org_slug=organization.slug)


@org_member_required()
def organization_dashboard(request, org_slug):
    """Organization-scoped overview dashboard."""
    org = request.organization
    membership = request.membership

    member_stats = org.memberships.aggregate(
        total_members=Count('id', filter=Q(status=Membership.STATUS_ACTIVE)),
        admin_count=Count('id', filter=Q(status=Membership.STATUS_ACTIVE, role=Membership.ROLE_ADMIN)),
        team_lead_count=Count('id', filter=Q(status=Membership.STATUS_ACTIVE, role=Membership.ROLE_TEAM_LEAD)),
        employee_count=Count('id', filter=Q(status=Membership.STATUS_ACTIVE, role=Membership.ROLE_EMPLOYEE)),
    )
    pending_invites_count = org.invitations.filter(
        status=OrganizationInvitation.STATUS_PENDING,
        expires_at__gt=timezone.now(),
    ).count()
    team_count = org.teams.count()
    recent_members = (
        org.memberships.filter(status=Membership.STATUS_ACTIVE)
        .select_related('user', 'user__profile')
        .order_by('-joined_at')[:6]
    )

    return render(
        request,
        'organizations/organization_dashboard.html',
        {
            'organization': org,
            'membership': membership,
            'member_stats': member_stats,
            'pending_invites_count': pending_invites_count,
            'team_count': team_count,
            'recent_members': recent_members,
        },
    )


@org_member_required(roles={Membership.ROLE_ADMIN})
def organization_settings(request, org_slug):
    """Allow a Company Admin to view and update organization profile details."""
    org = request.organization
    if request.method == 'POST':
        form = OrganizationForm(request.POST, request.FILES, instance=org)
        if form.is_valid():
            updated_org = form.save()
            messages.success(request, f'Organization "{updated_org.name}" settings saved.')
            return redirect('organizations:settings', org_slug=updated_org.slug)
        messages.error(request, 'Please correct the errors below.')
    else:
        form = OrganizationForm(instance=org)

    return render(
        request,
        'organizations/organization_settings.html',
        {'organization': org, 'membership': request.membership, 'form': form},
    )


@org_member_required()
def member_list(request, org_slug):
    """List employees in the organization and expose admin controls for Company Admins."""
    org = request.organization
    membership = request.membership

    members_qs = (
        org.memberships.select_related('user', 'user__profile', 'invited_by')
        .order_by('role', 'user__username')
    )
    if not membership.is_admin:
        members_qs = members_qs.filter(status=Membership.STATUS_ACTIVE)

    pending_invitations = OrganizationInvitation.objects.none()
    invite_form = None
    if membership.is_admin:
        pending_invitations = org.invitations.filter(
            status=OrganizationInvitation.STATUS_PENDING,
            expires_at__gt=timezone.now(),
        ).select_related('invited_by')
        invite_form = OrganizationInviteForm(organization=org)

    return render(
        request,
        'organizations/member_list.html',
        {
            'organization': org,
            'membership': membership,
            'members': members_qs,
            'role_choices': Membership.ROLE_CHOICES,
            'pending_invitations': pending_invitations,
            'invite_form': invite_form,
        },
    )


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def invite_member(request, org_slug):
    """Create a pending invitation for an employee email and send an invite link."""
    org = request.organization
    form = OrganizationInviteForm(request.POST, organization=org)
    if form.is_valid():
        with transaction.atomic():
            invitation = OrganizationInvitation.objects.create(
                organization=org,
                email=form.cleaned_data['email'],
                role=form.cleaned_data['role'],
                invited_by=request.user,
            )
        send_invitation_email(request, invitation)
        messages.success(request, f'Invitation sent to {invitation.email}.')
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    return redirect('organizations:member_list', org_slug=org.slug)


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def change_member_role(request, org_slug, member_id):
    """Change a member's organization role while protecting the last active Company Admin."""
    org = request.organization
    target_membership = get_object_or_404(Membership, id=member_id, organization=org)
    valid_roles = dict(Membership.ROLE_CHOICES)
    new_role = (request.POST.get('role') or '').strip()

    if new_role not in valid_roles:
        messages.error(request, 'Invalid role selected.')
        return redirect('organizations:member_list', org_slug=org.slug)

    if new_role == target_membership.role:
        messages.info(
            request,
            f'{target_membership.user.username} already has the {target_membership.get_role_display()} role.',
        )
        return redirect('organizations:member_list', org_slug=org.slug)

    if is_last_active_admin(org, target_membership) and new_role != Membership.ROLE_ADMIN:
        messages.error(request, 'Cannot demote the last active Company Admin.')
        return redirect('organizations:member_list', org_slug=org.slug)

    target_membership.role = new_role
    target_membership.save(update_fields=['role', 'updated_at'])
    messages.success(
        request,
        f'Updated {target_membership.user.username} to {target_membership.get_role_display()}.',
    )
    return redirect('organizations:member_list', org_slug=org.slug)


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def remove_member(request, org_slug, member_id):
    """Remove a member from the organization while protecting the last active Company Admin."""
    org = request.organization
    target_membership = get_object_or_404(Membership, id=member_id, organization=org)

    if is_last_active_admin(org, target_membership):
        messages.error(request, 'Cannot remove the last active Company Admin.')
        return redirect('organizations:member_list', org_slug=org.slug)

    username = target_membership.user.username
    removing_self = target_membership.user_id == request.user.id
    target_membership.delete()
    messages.success(request, f'Removed {username} from {org.name}.')

    if removing_self:
        request.session.pop(ACTIVE_ORG_SESSION_KEY, None)
        return redirect('organizations:list')

    return redirect('organizations:member_list', org_slug=org.slug)


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def revoke_invitation(request, org_slug, invite_id):
    """Revoke a pending organization invitation."""
    org = request.organization
    invitation = get_object_or_404(
        OrganizationInvitation,
        id=invite_id,
        organization=org,
        status=OrganizationInvitation.STATUS_PENDING,
    )
    invitation.status = OrganizationInvitation.STATUS_REVOKED
    invitation.save(update_fields=['status'])
    messages.success(request, f'Revoked invitation for {invitation.email}.')
    return redirect('organizations:member_list', org_slug=org.slug)


@login_required
def accept_invitation(request, token):
    """Accept an organization invitation if the authenticated user's email matches."""
    invitation = get_object_or_404(OrganizationInvitation, token=token)
    membership = accept_organization_invitation(request.user, invitation)
    set_active_organization(request, membership.organization)
    messages.success(
        request,
        f'You joined "{membership.organization.name}" as {membership.get_role_display()}.',
    )
    return redirect('organizations:dashboard', org_slug=membership.organization.slug)
