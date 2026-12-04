from django import forms

from organizations.models import Membership, Team
from .models import Project, ProjectMember


class ProjectForm(forms.ModelForm):
    """Validated form for creating and updating personal or organization projects."""

    class Meta:
        model = Project
        fields = ('name', 'description', 'status', 'team', 'start_date', 'end_date')
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Website Redesign'}),
            'description': forms.Textarea(
                attrs={'rows': 4, 'placeholder': 'Describe the project goals and scope...'}
            ),
            'start_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'end_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        self.fields['status'].required = False
        self.fields['start_date'].input_formats = ['%Y-%m-%d']
        self.fields['end_date'].input_formats = ['%Y-%m-%d']

        if organization is not None:
            if not self.instance.organization_id:
                self.instance.organization = organization
            self.fields['team'].queryset = Team.objects.filter(organization=organization).order_by('name')
            self.fields['team'].required = False
            self.fields['team'].empty_label = '— No dedicated team —'
        else:
            self.fields.pop('team', None)

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if not name:
            raise forms.ValidationError('Project name cannot be empty.')
        return name

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()

    def clean_status(self):
        status = (self.cleaned_data.get('status') or '').strip()
        if not status:
            return self.instance.status or Project.STATUS_ACTIVE
        return status

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'End date cannot be earlier than start date.')

        team = cleaned.get('team')
        if team and self.organization and team.organization_id != self.organization.id:
            self.add_error('team', 'Selected team must belong to this organization.')
        return cleaned


class AddProjectMemberForm(forms.Form):
    """Add an active organization member to a project."""

    membership = forms.ModelChoiceField(
        queryset=Membership.objects.none(),
        label='Employee',
    )
    role = forms.ChoiceField(
        choices=ProjectMember.ROLE_CHOICES,
        initial=ProjectMember.ROLE_CONTRIBUTOR,
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        if project and project.organization_id:
            existing_ids = ProjectMember.objects.filter(project=project).values_list(
                'membership_id', flat=True
            )
            self.fields['membership'].queryset = (
                Membership.objects.filter(
                    organization_id=project.organization_id,
                    status=Membership.STATUS_ACTIVE,
                )
                .exclude(pk__in=existing_ids)
                .select_related('user')
                .order_by('user__username')
            )
            self.fields['membership'].label_from_instance = (
                lambda m: f'{m.user.get_full_name() or m.user.username} ({m.get_role_display()})'
            )
        self.fields['membership'].empty_label = '— Select employee —'
