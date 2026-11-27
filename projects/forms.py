from django import forms

from .models import Project


class ProjectForm(forms.ModelForm):
    """Validated form for creating and updating projects."""

    class Meta:
        model = Project
        fields = ('name', 'description')
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Website Redesign'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Describe the project goals and scope...'}),
        }

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if not name:
            raise forms.ValidationError('Project name cannot be empty.')
        return name

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()
