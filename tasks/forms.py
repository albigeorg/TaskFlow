from django import forms

from organizations.models import Membership
from .models import Task, TaskAttachment, TaskComment


class TaskForm(forms.ModelForm):
    """Validated form for creating and updating tasks, with optional org member assignment."""

    class Meta:
        model = Task
        fields = ('title', 'description', 'priority', 'due_date', 'assigned_to')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Implement API authentication'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Task acceptance criteria or notes...'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project or getattr(self.instance, 'project', None)
        if self.project and not self.instance.project_id:
            self.instance.project = self.project
        self.fields['due_date'].input_formats = ['%Y-%m-%d']

        if self.project and self.project.organization_id:
            self.fields['assigned_to'].queryset = (
                Membership.objects.filter(
                    organization_id=self.project.organization_id,
                    status=Membership.STATUS_ACTIVE,
                )
                .select_related('user')
                .order_by('user__username')
            )
            self.fields['assigned_to'].label_from_instance = (
                lambda m: f'{m.user.get_full_name() or m.user.username} ({m.get_role_display()})'
            )
            self.fields['assigned_to'].required = False
            self.fields['assigned_to'].empty_label = '— Unassigned —'
        else:
            self.fields.pop('assigned_to', None)

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if not title:
            raise forms.ValidationError('Task title cannot be empty.')
        return title

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()

    def clean_assigned_to(self):
        assignee = self.cleaned_data.get('assigned_to')
        if assignee and self.project and self.project.organization_id:
            if assignee.organization_id != self.project.organization_id:
                raise forms.ValidationError('Assignee must belong to the same organization as the project.')
            if assignee.status != Membership.STATUS_ACTIVE:
                raise forms.ValidationError('Assignee must be an active member.')
        return assignee


class TaskCommentForm(forms.ModelForm):
    """Validated comment form for task collaboration."""

    class Meta:
        model = TaskComment
        fields = ('body',)
        widgets = {
            'body': forms.Textarea(
                attrs={'rows': 3, 'placeholder': 'Write an update, question, or feedback...'}
            ),
        }

    def clean_body(self):
        body = (self.cleaned_data.get('body') or '').strip()
        if not body:
            raise forms.ValidationError('Comment cannot be empty.')
        return body


class TaskAttachmentForm(forms.ModelForm):
    """Validated attachment upload form for tasks."""

    class Meta:
        model = TaskAttachment
        fields = ('file',)
