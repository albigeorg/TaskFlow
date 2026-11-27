from django import forms
from django.utils.text import slugify

from .models import Membership, Organization, OrganizationInvitation


class OrganizationForm(forms.ModelForm):
    """Form for creating and updating an Organization."""

    slug = forms.SlugField(
        required=False,
        help_text='Optional URL identifier. Auto-generated from company name if left blank.',
    )

    class Meta:
        model = Organization
        fields = ('name', 'slug', 'description', 'logo')
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Acme Engineering'}),
            'slug': forms.TextInput(attrs={'placeholder': 'e.g. acme-engineering'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Describe your organization...'}),
        }

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if not name:
            raise forms.ValidationError('Organization name cannot be empty.')
        return name

    def clean_slug(self):
        raw_slug = (self.cleaned_data.get('slug') or '').strip()
        if not raw_slug:
            return ''
        normalized = slugify(raw_slug)
        if not normalized:
            raise forms.ValidationError('Slug must contain letters, numbers, or hyphens.')
        qs = Organization.objects.filter(slug=normalized)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('This organization URL slug is already taken.')
        return normalized

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()


class OrganizationInviteForm(forms.Form):
    """Form for Company Admins to invite an employee to their organization."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'placeholder': 'colleague@company.com'}),
    )
    role = forms.ChoiceField(
        choices=Membership.ROLE_CHOICES,
        initial=Membership.ROLE_EMPLOYEE,
    )

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if self.organization:
            if Membership.objects.filter(
                organization=self.organization,
                user__email__iexact=email,
                status=Membership.STATUS_ACTIVE,
            ).exists():
                raise forms.ValidationError('A user with this email is already an active member of this organization.')
            if OrganizationInvitation.objects.filter(
                organization=self.organization,
                email__iexact=email,
                status=OrganizationInvitation.STATUS_PENDING,
            ).exists():
                raise forms.ValidationError('A pending invitation already exists for this email address.')
        return email
