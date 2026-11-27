from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm, UserCreationForm

from .models import UserProfile

User = get_user_model()


class UserRegistrationForm(UserCreationForm):
    """User registration form requiring a unique email address."""

    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data.get('first_name', '').strip()
        user.last_name = self.cleaned_data.get('last_name', '').strip()
        if commit:
            user.save()
        return user


class UserUpdateForm(forms.ModelForm):
    """Form for updating core user identity fields."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account is already using this email address.')
        return email


class ProfileUpdateForm(forms.ModelForm):
    """Form for updating optional profile details."""

    class Meta:
        model = UserProfile
        fields = ('job_title', 'phone', 'bio')
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
        }


class StyledAuthenticationForm(AuthenticationForm):
    """Authentication form with consistent HTML attributes."""

    username = forms.CharField(widget=forms.TextInput(attrs={'autofocus': True, 'placeholder': 'Username'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'Password'}))


__all__ = [
    'UserRegistrationForm',
    'UserUpdateForm',
    'ProfileUpdateForm',
    'StyledAuthenticationForm',
    'PasswordChangeForm',
    'PasswordResetForm',
    'SetPasswordForm',
]
