from django import forms

from .models import Task


class TaskForm(forms.ModelForm):
    """Validated form for creating and updating tasks."""

    class Meta:
        model = Task
        fields = ('title', 'description', 'priority', 'due_date')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Implement API authentication'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Task acceptance criteria or notes...'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_date'].input_formats = ['%Y-%m-%d']

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if not title:
            raise forms.ValidationError('Task title cannot be empty.')
        return title

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()
