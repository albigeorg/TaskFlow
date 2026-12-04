"""Forms for Team and TeamMember management within an organization."""

from django import forms

from .models import Membership, Team, TeamMember


class TeamForm(forms.ModelForm):
    """Create or update a Team scoped to an organization."""

    class Meta:
        model = Team
        fields = ['name', 'description', 'team_lead']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Team name'}),
            'description': forms.Textarea(
                attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional description'}
            ),
            'team_lead': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        if organization:
            self.fields['team_lead'].queryset = (
                Membership.objects.filter(
                    organization=organization,
                    status=Membership.STATUS_ACTIVE,
                ).select_related('user')
            )
            self.fields['team_lead'].label_from_instance = (
                lambda m: f'{m.user.get_full_name() or m.user.username} ({m.get_role_display()})'
            )
        self.fields['team_lead'].required = False
        self.fields['team_lead'].empty_label = '— No team lead —'

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if len(name) < 2:
            raise forms.ValidationError('Team name must be at least 2 characters.')
        return name

    def clean(self):
        cleaned = super().clean()
        team_lead = cleaned.get('team_lead')
        if team_lead:
            if team_lead.status != Membership.STATUS_ACTIVE:
                self.add_error('team_lead', 'Selected team lead must be an active member.')
            elif self.organization and team_lead.organization_id != self.organization.pk:
                self.add_error('team_lead', 'Selected team lead must belong to this organization.')
        return cleaned


class AddTeamMemberForm(forms.Form):
    """Select an organization member to add to a team."""

    membership = forms.ModelChoiceField(
        queryset=Membership.objects.none(),
        label='Member',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    def __init__(self, *args, team=None, **kwargs):
        super().__init__(*args, **kwargs)
        if team:
            # Exclude already-added members
            existing_ids = TeamMember.objects.filter(team=team).values_list(
                'membership_id', flat=True
            )
            self.fields['membership'].queryset = (
                Membership.objects.filter(
                    organization=team.organization,
                    status=Membership.STATUS_ACTIVE,
                )
                .exclude(pk__in=existing_ids)
                .select_related('user')
            )
            self.fields['membership'].label_from_instance = (
                lambda m: f'{m.user.get_full_name() or m.user.username} ({m.get_role_display()})'
            )
        self.fields['membership'].empty_label = '— Select a member —'
