"""Views for Team management within an organization."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import org_member_required
from .models import Membership, Team, TeamMember
from .team_forms import AddTeamMemberForm, TeamForm


@org_member_required()
def team_list(request, org_slug):
    """List teams in the organization accessible to the current member."""
    org = request.organization
    membership = request.membership

    teams = (
        org.teams.select_related('team_lead__user')
        .annotate(member_count=Count('team_members', distinct=True))
        .order_by('name')
    )

    if not membership.is_admin and not membership.is_team_lead:
        teams = teams.filter(
            Q(team_members__membership=membership) | Q(team_lead=membership)
        ).distinct()

    return render(
        request,
        'organizations/team_list.html',
        {
            'organization': org,
            'membership': membership,
            'teams': teams,
        },
    )


@org_member_required(roles={Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD})
def create_team(request, org_slug):
    """Create a new team in the organization (admin or team lead)."""
    org = request.organization
    membership = request.membership

    if request.method == 'POST':
        form = TeamForm(request.POST, organization=org)
        if form.is_valid():
            try:
                with transaction.atomic():
                    team = form.save(commit=False)
                    team.organization = org
                    team.created_by = request.user
                    team.save()
                messages.success(request, f'Team "{team.name}" created.')
                return redirect('organizations:team_detail', org_slug=org_slug, team_id=team.pk)
            except IntegrityError:
                messages.error(
                    request, f'A team named "{form.cleaned_data["name"]}" already exists.'
                )
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = TeamForm(organization=org)

    return render(
        request,
        'organizations/team_form.html',
        {
            'organization': org,
            'membership': membership,
            'form': form,
            'form_title': 'Create Team',
        },
    )


@org_member_required()
def team_detail(request, org_slug, team_id):
    """Detail view: team info + member list."""
    org = request.organization
    membership = request.membership
    team = get_object_or_404(Team, pk=team_id, organization=org)

    # Only admins, the team lead, and team members can view the detail
    is_team_lead_of_this = team.team_lead_id == membership.pk
    is_in_team = TeamMember.objects.filter(team=team, membership=membership).exists()
    if not (membership.is_admin or is_team_lead_of_this or is_in_team):
        messages.error(request, 'You are not a member of this team.')
        return redirect('organizations:team_list', org_slug=org_slug)

    team_members = (
        team.team_members.select_related('membership__user', 'membership__user__profile')
        .order_by('membership__user__username')
    )
    can_manage = membership.is_admin or is_team_lead_of_this
    add_form = AddTeamMemberForm(team=team) if can_manage else None
    active_org_members = (
        org.memberships.filter(status=Membership.STATUS_ACTIVE)
        .select_related('user')
        .order_by('user__username')
        if membership.is_admin
        else Membership.objects.none()
    )

    return render(
        request,
        'organizations/team_detail.html',
        {
            'organization': org,
            'membership': membership,
            'team': team,
            'team_members': team_members,
            'can_manage': can_manage,
            'is_team_lead_of_this': is_team_lead_of_this,
            'add_form': add_form,
            'active_org_members': active_org_members,
        },
    )


@org_member_required(roles={Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD})
def edit_team(request, org_slug, team_id):
    """Edit team name, description, and team lead."""
    org = request.organization
    membership = request.membership
    team = get_object_or_404(Team, pk=team_id, organization=org)

    # Team leads can only edit teams they lead
    if membership.is_team_lead and not membership.is_admin:
        if team.team_lead_id != membership.pk:
            messages.error(request, 'You can only edit teams you lead.')
            return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)

    if request.method == 'POST':
        form = TeamForm(request.POST, instance=team, organization=org)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
                messages.success(request, f'Team "{team.name}" updated.')
                return redirect('organizations:team_detail', org_slug=org_slug, team_id=team.pk)
            except IntegrityError:
                messages.error(
                    request, f'A team named "{form.cleaned_data["name"]}" already exists.'
                )
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = TeamForm(instance=team, organization=org)

    return render(
        request,
        'organizations/team_form.html',
        {
            'organization': org,
            'membership': membership,
            'form': form,
            'team': team,
            'form_title': f'Edit Team: {team.name}',
        },
    )


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def delete_team(request, org_slug, team_id):
    """Delete a team (admin only)."""
    org = request.organization
    team = get_object_or_404(Team, pk=team_id, organization=org)
    name = team.name
    team.delete()
    messages.success(request, f'Team "{name}" deleted.')
    return redirect('organizations:team_list', org_slug=org_slug)


@org_member_required(roles={Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD})
@require_POST
def add_team_member(request, org_slug, team_id):
    """Add an organization member to the team."""
    org = request.organization
    membership = request.membership
    team = get_object_or_404(Team, pk=team_id, organization=org)

    # Team leads can only manage teams they lead
    if membership.is_team_lead and not membership.is_admin:
        if team.team_lead_id != membership.pk:
            messages.error(request, 'You can only manage teams you lead.')
            return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)

    form = AddTeamMemberForm(request.POST, team=team)
    if form.is_valid():
        target_membership = form.cleaned_data['membership']
        # Validate cross-org safety
        if target_membership.organization_id != org.pk:
            messages.error(request, 'That member does not belong to this organization.')
            return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)
        try:
            with transaction.atomic():
                TeamMember.objects.create(team=team, membership=target_membership)
            messages.success(
                request,
                f'{target_membership.user.username} added to team "{team.name}".',
            )
        except IntegrityError:
            messages.error(
                request,
                f'{target_membership.user.username} is already in this team.',
            )
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)

    return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)


@org_member_required(roles={Membership.ROLE_ADMIN, Membership.ROLE_TEAM_LEAD})
@require_POST
def remove_team_member(request, org_slug, team_id, member_id):
    """Remove a member from the team."""
    org = request.organization
    membership = request.membership
    team = get_object_or_404(Team, pk=team_id, organization=org)

    # Team leads can only manage teams they lead
    if membership.is_team_lead and not membership.is_admin:
        if team.team_lead_id != membership.pk:
            messages.error(request, 'You can only manage teams you lead.')
            return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)

    team_member = get_object_or_404(TeamMember, pk=member_id, team=team)
    username = team_member.membership.user.username
    team_member.delete()
    messages.success(request, f'{username} removed from team "{team.name}".')
    return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)


@org_member_required(roles={Membership.ROLE_ADMIN})
@require_POST
def assign_team_lead(request, org_slug, team_id):
    """Assign or change the team lead (admin only)."""
    org = request.organization
    team = get_object_or_404(Team, pk=team_id, organization=org)

    lead_membership_id = request.POST.get('team_lead')
    if not lead_membership_id:
        # Clear team lead
        team.team_lead = None
        team.save(update_fields=['team_lead', 'updated_at'])
        messages.success(request, f'Team lead cleared for "{team.name}".')
        return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)

    new_lead = get_object_or_404(
        Membership,
        pk=lead_membership_id,
        organization=org,
        status=Membership.STATUS_ACTIVE,
    )
    team.team_lead = new_lead
    team.save(update_fields=['team_lead', 'updated_at'])
    messages.success(
        request,
        f'{new_lead.user.username} assigned as team lead of "{team.name}".',
    )
    return redirect('organizations:team_detail', org_slug=org_slug, team_id=team_id)
